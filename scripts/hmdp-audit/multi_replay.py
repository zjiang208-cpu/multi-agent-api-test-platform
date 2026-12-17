"""Offline paired replay of pinned synthetic A/B/C/D outputs and E scenario."""
import hashlib
import json
import secrets
import ssl
import re

import httpx

from platform_pilot import convert, PilotTransport, TestCase, HttpExecutor, ProjectSettings
from multi_experiment import OPS, ROOT, ScenarioProposal
from app.executor.scenario import ScenarioExecutor
from app.models.testpoints import TestPoint
from app.workflow.assertion_rules import enrich_case_assertions, normalize_array_assertions
from app.cases.validator import validate_case

POINT_PIN='3134f75adf73dee28cc731b2e3231c16df3778eae112aece5b45fe0c67456e32'

PIN='8802e648b7198970f2deacb2a0f9abea14fb49b12bc786a518ec413ccd00d865'


def inputs():
    names=sorted([f'arms-{k}.json' for k in OPS]+[f'{k}-A.json' for k in OPS]+['E-clarified.json'],key=str.lower)
    raw={n:(ROOT/n).read_bytes() for n in names}
    if hashlib.sha256(b''.join(raw.values())).hexdigest()!=PIN:
        raise ValueError('Unreviewed case file')
    return {n:json.loads(v) for n,v in raw.items()}


def quality_case(case, points):
    # Preserve reviewed requests and manual assertions. Recheck only auto-added
    # positive existence checks against the original test points.
    def generated(a):
        return a.type=='json_exists' and a.expected is True and '-BASIC-EXISTS-' in a.assertion_id

    base=case.model_copy(update={'assertions':[a for a in case.assertions if not generated(a)]})
    rebuilt=enrich_case_assertions(base,[p for p in points if p.point_id in case.test_point_ids])
    supported={a.path for a in rebuilt.assertions if generated(a)}
    retained=[a for a in case.assertions if not generated(a) or a.path in supported]
    if not retained:
        raise ValueError('Empty assertion set')
    return normalize_array_assertions(case.model_copy(update={'assertions':retained}))


def cases(data):
    raw_points={k:(ROOT/(k+'-nlu.json')).read_bytes() for k in sorted(OPS)}
    if hashlib.sha256(b''.join(raw_points.values())).hexdigest()!=POINT_PIN:
        raise ValueError('Unreviewed test points')
    for key,op in OPS.items():
        for i,c in enumerate(data[key+'-A.json']['cases']):
            yield 'A',key,convert(c,'single-'+key+'-'+str(i+1)),c['auth']
        for arm in 'BCD':
            for raw in data['arms-'+key+'.json'][arm]:
                c=TestCase.model_validate(raw)
                auth=(op.contract_metadata['auth_required'] or
                      (key=='blog' and '已登录' in c.title))
                if c.request.headers or any(a.type=='status_code' and a.expected==401 for a in c.assertions):
                    auth=False
                yield arm,key,c,auth
                if arm=='D':
                    points=[TestPoint.model_validate(p) for p in json.loads(raw_points[key])['test_points']['points']]
                    yield 'D_quality',key,quality_case(c,points),auth
                if arm=='B' and (ROOT/'offline').is_dir():
                    # Reuse the original reviewed request. Only allow a subset of the
                    # original auto-enriched assertions to be removed in the paired run.
                    new=json.loads((ROOT/'offline'/('arms-'+key+'.json')).read_text('utf8'))['B']
                    alt,=[item for item in new if item['case_id']==c.case_id]
                    existing={a.assertion_id for a in c.assertions}
                    retained={a['assertion_id'] for a in alt['assertions']}
                    if not retained or not retained<=existing or any('-BASIC-EXISTS-' not in x for x in existing-retained):
                        raise ValueError('Unexpected offline differences')
                    adjusted=c.model_copy(update={'assertions':[a for a in c.assertions if a.assertion_id in retained]})
                    yield 'B_fixed',key,adjusted,auth


def describe(result):
    return dict(status=result.status,http=result.status_code,error=result.error_category,
                assertions=len(result.assertion_results),
                failed=[dict(path=a.path,kind=a.type,expected=a.expected,actual=a.actual)
                        for a in result.assertion_results if not a.passed])


class SessionTransport(httpx.AsyncBaseTransport):
    def __init__(self,token,ctx):
        self.token=token
        self.ctx=ctx

    async def handle_async_request(self,request):
        if request.method in ('POST','DELETE'):
            request.headers['authorization']=self.token
        async with httpx.AsyncHTTPTransport(verify=self.ctx,trust_env=False) as transport:
            response=await transport.handle_async_request(request)
            await response.aread()
            return httpx.Response(response.status_code,content=response.content,
                                  headers={'content-type':'application/json'},request=request)


async def replay_multi(port,q,redis,before,snapshot,variant):
    data=inputs()
    token=secrets.token_hex(24)
    session='login:token:'+token
    settings=ProjectSettings(sut_target={'base_url':f'http://127.0.0.1:{port}'})
    tls=ssl.create_default_context()
    if redis('DBSIZE')!='0' or snapshot(q)!=before:
        raise RuntimeError('Unclean baseline')
    redis('HSET',session,'id','1','nickName','Alpha','icon','a.png')
    redis('EXPIRE',session,'600')
    redis('ZADD','blog:liked:1','1','1')
    rows=[]
    for arm,key,case,auth in cases(data):
        if arm=='D_quality':
            # References were checked at generation. This replay checks execution semantics.
            errors=validate_case(case,operation=OPS[key],known_test_points=set(case.test_point_ids),
                known_evidence=set(case.evidence_refs).union(*(a.evidence_refs for a in case.assertions)))
            if errors:
                rows.append(dict(arm=arm,key=key,id=case.case_id,status='blocked',reasons=errors))
                continue
        req=case.request
        path=HttpExecutor._render_url('',req.path,req.path_params)
        if req.method!=OPS[key].method or re.sub(r'/-?\d+$','/{id}',path)!=OPS[key].path:
            raise RuntimeError('Out-of-scope path '+path)
        if req.headers not in ({},{'Authorization':'$AUTH_FIXTURE[nonexistent:token]'}):
            raise RuntimeError('Unreviewed headers')
        result=await HttpExecutor(max_attempts=1,auth_token=token if auth else None,
                 transport=PilotTransport(verify=tls,trust_env=False)).execute(case,settings)
        rows.append(dict(arm=arm,key=key,id=case.case_id,title=case.title,auth=auth,**describe(result)))
        if req.method!='GET':
            q.execute('DELETE FROM tb_shop_type WHERE id>3')
            q.execute('SELECT COUNT(*) FROM tb_shop_type WHERE id=3')
            if q.fetchone()==(0,):
                q.execute("INSERT INTO tb_shop_type(id,name,sort,create_time,update_time) VALUES(3,'Music',1,%s,%s)",
                          before['tb_shop_type'][2][-2:])
            q.execute('DELETE FROM tb_user_info WHERE user_id=1')
            if snapshot(q)!=before:
                raise RuntimeError('Unexpected write '+case.case_id)
        if key in ('list','create','delete'):
            redis('DEL','cache:shopType')
        if key=='shop':
            redis('DEL','cache:shop:1','cache:shop:2','cache:shop:999')
    proposal=ScenarioProposal.model_validate(data['E-clarified.json'])
    plan=proposal.scenario
    if proposal.questions or not plan:
        raise RuntimeError('Unresolved scenario')
    for step in [*plan.setup,*plan.steps,*plan.cleanup]:
        op=OPS[proposal.operation_bindings[step.step_id]]
        if step.case.request.method!=op.method or step.case.request.path!=op.path:
            raise RuntimeError('Unexpected scenario binding')
    runner=ScenarioExecutor(transport=SessionTransport(token,tls))
    result=await runner.execute(plan,settings,runner.approve(plan,settings))
    flow={'status':result.status,'cleanup':result.cleanup_status,
          'steps':[dict(step=s.step_id,status=s.status,result=describe(s.execution) if s.execution else None) for s in result.steps]}
    redis('DEL',session,'blog:liked:1','cache:shopType')
    if snapshot(q)!=before or redis('DBSIZE')!='0':
        raise RuntimeError('Unrestored state')
    for arm in ('A','B','C','D','B_fixed','D_quality'):
        subset=[r for r in rows if r['arm']==arm]
        print(variant,arm,sum(r['status']=='passed' for r in subset),len(subset),flush=True)
    print(variant,flow['status'],flow['cleanup'],flush=True)
    return {'variant':variant,'cases':rows,'scenario':flow,'pin':PIN,'point_pin':POINT_PIN}
