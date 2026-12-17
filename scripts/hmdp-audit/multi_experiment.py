"""One authorized DeepSeek experiment. Offline fixtures only. Never sends Java sources."""
import json, hashlib, time, os, argparse, tempfile, sys
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
ledger_lock=Lock()
from pathlib import Path
from dataclasses import asdict
from datetime import datetime, timezone
from generate_pilot import SYSTEM, Suite
from app.workflow.agents import provider_agent, LlmTelemetry
from app.workflow.graph import ApiTestWorkflow
from app.workflow.models import RequirementAgentOutput, DesignerAgentOutput, ReviewerAgentOutput
from app.workflow.prompts import (REQUIREMENT_AGENT_SYSTEM,DESIGNER_AGENT_SYSTEM,REVIEWER_AGENT_SYSTEM,WORKFLOW_PROMPT_VERSION)
from app.providers.llm import OpenAICompatibleProvider, ProviderError
from app.projects.store import ProjectStore
from app.projects.service import ProjectService
from app.models.projects import TestProject, TestProjectCreate, ProjectSettings
from app.models.contracts import OperationContract
from app.requirements.operation_store import OperationStore
from app.scenarios.generation import ScenarioProposal, SYSTEM_PROMPT
from app.cases.contract_review import readback_plan

ROOT=Path(__file__).resolve().parents[2]/'output/hmdp-multi-20261216'
MODEL='deepseek-flash'
COST_CAP=1_980_000  # micro CNY, single ledger for all stages, including failed calls
RULES={
'hot':('GET /blog/hot','公开。current为整数默认1，每页10条，data数组，liked降序，同赞按id降序。合成数据只有12条：id 1至4的liked=1，5至12的liked=2。超页空数组，current小于1报current must be greater than 0。匿名isLike=false。'),
'create':('POST /shop-type','登录。JSON对象name必填，trim后1至32字符否则报shop type name is invalid，已存在Food报shop type name already exists。sort非负整数否则报shop type sort is invalid，缺省0。成功data含自增id、name、sort。新名称用NewType。创建应清理类型列表缓存，之后列表可读到新类型。'),
'blog':('GET /blog/{id}','公开。笔记1、2均存在，作者昵称Alpha，请检查data内name和isLike，匿名均false，已登录用户只点赞1。999报blog not found，0报blogId is invalid。'),
'list':('GET /shop-type/list','公开。data数组按sort升序，初始3条记录，sort分别1、1、2，同值顺序不保证，不返回createTime、updateTime。结果有缓存。'),
'delete':('DELETE /shop-type/{id}','登录。1被引用报shop type has shops and cannot be deleted，3存在未引用可删，999不存在报shop type not found，0报shop type id is invalid。删除成功仅success=true，清理列表缓存。'),
'shop':('GET /shop/{id}','公开。1存在，data.name=Shop1，area=East、avgPrice=50、openHours=9-5。2存在，name=Shop2且不返回上述三个可空字段。0或负数报shop id is invalid，999报shop not found。'),
'profile':('PUT /user/info','登录。JSON对象允许city最长64和introduce最长128，超长报user info is too long，首次自动创建，不能改他人、粉丝数等。成功仅success=true。JSON字面量null返回HTTP400且success=false，errorMsg=Request body is invalid。'),
'page':('GET /shop/of/type','公开。必填整数typeId，整数current默认1，每页5条按id升序。类型1有商铺1至6，类型999无店，超页与无店data均为空数组。typeId或current小于1分别报typeId must be greater than 0或current must be greater than 0。'),
'voucher':('GET /voucher/{id}','公开。普通券1下架status=2仍可查，data无stock、beginTime、endTime；秒杀券2已过期仍返回stock=4及beginTime、endTime。999报voucher not found。'),
'me':('GET /user/me','登录。data仅含id=1、nickName=Alpha、icon=a.png，不含phone和password。未登录401无响应体。'),
}
COMMON='合成独立用例，每例初态一致。正常HTTP200，success=true；业务错误HTTP200，success=false，errorMsg为指定原文。需登录接口匿名401无响应体。平台注入合成会话，默认公开接口匿名。仅用给定数据，不推测其他字段。'
LIMIT=' 单接口仅设计3至6个关键用例或测试点。保持简洁。请求使用路径模板及path_params。优先验证业务值。不要输出真实凭证。'
def operation(key):
    route,rule=RULES[key]
    method,path=route.split()
    names={'hot':['current'],'page':['typeId','current']}.get(key,['id'] if '{id}' in path else [])
    return OperationContract(operation_id=key, method=method,path=path,
        parameters=[dict(name=n,location='path' if n=='id' else 'query',type='integer',required=n!='current') for n in names],
        responses=[dict(status_code=200,description='success 或业务错误')],
        contract_metadata=dict(auth_required=rule.startswith('登录'),response_field_hints=['$.data.name','$.data.isLike'] if key=='blog' else []))
OPS={k:operation(k) for k in RULES}

def dump(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    tmp.replace(path)

def spent():
    return sum(json.loads(p.read_text('utf8'))['charged_upper'] for p in ROOT.glob('bill-*.json'))

class Budgeted(OpenAICompatibleProvider):
    def __init__(self,label,cap):
        super().__init__(base_url='https://api.deepseek.com',model=MODEL,api_key_ref='env:DEEPSEEK_API_KEY',max_tokens=cap,timeout_seconds=140)
        self.label=label
    def complete(self, *,system,user,response_model,thinking_mode='disabled'):
        label=self.label
        path=ROOT/(label+'.json')
        if path.exists():
            return response_model.model_validate_json(path.read_text('utf8'))
        if not getattr(self,'paid_enabled',False):
            raise RuntimeError('Offline replay missing '+label)
        prior=ROOT/('bill-'+label+'.json')
        if prior.exists():
            problem=json.loads(prior.read_text('utf8'))
            if problem['status'] not in {'schema_validation','output_truncated','invalid_json'}:
                raise RuntimeError('Prior attempt not eligible for retry')
            label+='-retry'
            system+='\n上次结构验证未通过。动态补证已关闭，evidence_gaps 必须为 []。严格遵守返回结构，精简重复内容。'
        limit=len((system+user+json.dumps(response_model.model_json_schema())).encode())+2048
        reserved=limit*2+self.max_tokens*8
        bill=ROOT/('bill-'+label+'.json')
        rec=dict(started_utc=datetime.now(timezone.utc).isoformat(),
                 charged_upper=reserved,status='reserved',model=MODEL,max_tokens=self.max_tokens,
                 input_limit=limit,request_sha=hashlib.sha256((system+user).encode()).hexdigest(),prompt_version=WORKFLOW_PROMPT_VERSION)
        with ledger_lock:
            if spent()+reserved>COST_CAP:
                raise RuntimeError('budget stop')
            with bill.open('x') as f: json.dump(rec,f)
        t=time.monotonic()
        try:
            value=super().complete(system=system,user=user,response_model=response_model,thinking_mode='disabled')
            dump(path,value.model_dump(mode='json'))
            rec['status']='ok'
            return value
        except ProviderError as e:
            rec['status']=e.category
            rec['issues']=e.validation_issues[:3]
            raise
        finally:
            info=self.last_call_info
            rec.update(asdict(info),seconds=round(time.monotonic()-t,2),
                       finished_utc=datetime.now(timezone.utc).isoformat())
            if info.prompt_tokens and info.completion_tokens is not None:
                rec['charged_upper']=info.prompt_tokens*2+info.completion_tokens*8
            with ledger_lock:
                dump(bill,rec)
                print(label,rec['status'],info.response_model,rec['charged_upper'],spent(),flush=True)
            if info.response_model and 'flash' not in info.response_model.lower():
                raise SystemExit('Unexpected response model')

def agent(key,stage,system,model,cap,tel):
    return provider_agent(Budgeted(key+'-'+stage,cap),system_prompt=system+LIMIT,response_model=model,
                          telemetry=tel,stage=stage,thinking_mode='disabled',max_attempts=1)

def scenario(clarified=False):
    catalog=[OPS[k] for k in ['create','list','delete']]
    payload=dict(operations=[o.model_dump(mode='json') for o in catalog],
        readback_candidates=readback_plan(OPS['create'],catalog),
        requirement=COMMON+' '.join(RULES[k][1] for k in ['list','create','delete'])+
          ' 请设计验证创建后列表缓存一致性的场景。使用新类型NewType，sort=0。需通过接口清理新建记录。会话由环境注入。每步包含HTTP和业务断言，断言路径只用简单JSON路径。')
    if clarified:
        payload['clarification']='已核实：列表每条记录包含id、name、sort；创建响应的data.id就是删除接口接受的id。已有记录sort均大于0。执行器仅支持status_code、json_value、json_type、json_exists。路径仅允许$.field和$.data[0].field等非负数字下标，不允许length、通配符、筛选器或路径中的变量。可在expected、path_params里使用导出的变量。无其他疑问则questions为空。'
    Budgeted('E-clarified' if clarified else 'E-scenario',4500).complete(system=SYSTEM_PROMPT,user=json.dumps(payload,ensure_ascii=False),response_model=ScenarioProposal)

def run_one(key,folder,output_dir=ROOT):
    text=RULES[key][0]+'\n'+COMMON+RULES[key][1]
    tel=LlmTelemetry()
    op=OPS[key]
    service=ProjectService(ProjectStore(folder))
    project=TestProject.new(TestProjectCreate(name='synthetic',settings=ProjectSettings(sut_target={'base_url':'http://127.0.0.1:8081'})))
    service.store.save(project)
    OperationStore(folder,project.project_id).save_many(list(OPS.values()))
    g=ApiTestWorkflow(project_service=service,data_dir=folder,telemetry=tel,
        nlu_agent=agent(key,'nlu',REQUIREMENT_AGENT_SYSTEM,RequirementAgentOutput,4400,tel),
        designer_agent=agent(key,'designer',DESIGNER_AGENT_SYSTEM,DesignerAgentOutput,6200,tel),
        reviewer_agent=agent(key,'reviewer',REVIEWER_AGENT_SYSTEM,ReviewerAgentOutput,2500,tel))
    state=g.invoke_nlu(dict(workflow_id='eval-'+key,project_id=project.project_id,operation_id=key,
        input_document=text,input_document_id='synthetic-'+key,include_optional_evidence=False,events=[]))
    # Isolated ablation calls the same pure design nodes. Never create a user approval or run a live project.
    if state['operation'].operation_key!=op.operation_key or state['requirement'].api.operation_key!=op.operation_key:
        raise ValueError('operation drift')
    state.update(g._designer_agent_node(state))
    out={'B':[c.model_dump(mode='json') for c in state['draft_cases'].cases],'notes':state['designer_notes']}
    target=output_dir/('arms-'+key+'.json')
    dump(target,out)
    # Frozen Reviewer references include the old assertion IDs. Do not reinterpret
    # them against changed drafts or regenerate a paid review during a B-only comparison.
    if output_dir!=ROOT:
        return
    state.update(g._reviewer_agent_node(state))
    reviewed=g._final_case_assembler(state)['final_cases']
    out['C']=[c.model_dump(mode='json') for c in reviewed.cases]
    out['gaps']=reviewed.remaining_gaps
    dump(target,out)
    if g._route_after_review(state)=='supplement':
        g.designer_agent=agent(key,'supplement',DESIGNER_AGENT_SYSTEM,DesignerAgentOutput,4200,tel)
        state.update(g._supplement_designer_agent_node(state))
        state.update(g._local_final_validator_node(state))
    final=g._final_case_assembler(state)['final_cases']
    out['D']=[c.model_dump(mode='json') for c in final.cases]
    out['added']=final.added_case_ids
    out['remaining']=final.remaining_gaps
    dump(target,out)
    print(key, [len(out[a]) for a in 'BCD'], flush=True)

def baseline(key):
    text=RULES[key][0]+'\n'+COMMON+RULES[key][1]
    Budgeted(key+'-A',3000).complete(system=SYSTEM.replace('10至14','3至6'),user=text,response_model=Suite)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('tasks',nargs='+')
    parser.add_argument('--generate',action='store_true',help='Permit new billed calls within this ledger only')
    args=parser.parse_args()
    Budgeted.paid_enabled=args.generate
    ROOT.mkdir(parents=True,exist_ok=True)
    lock=ROOT/'running.lock'
    with lock.open('x') as f: f.write(str(os.getpid()))
    def work(task):
            try:
                if task=='scenario': scenario()
                elif task=='clarified': scenario(True)
                elif task.startswith('A-'): baseline(task[2:])
                else:
                    with tempfile.TemporaryDirectory() as d:
                        output=ROOT if args.generate else ROOT/'offline'
                        output.mkdir(exist_ok=True)
                        run_one(task,Path(d),output)
            except Exception as e:
                print(task,type(e).__name__,str(e)[:260],flush=True)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(work,args.tasks))
    finally:
        lock.unlink()
