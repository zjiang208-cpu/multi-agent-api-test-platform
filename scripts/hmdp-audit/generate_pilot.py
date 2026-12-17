"""One-shot generation. No retries. Does not start services or execute cases."""
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
from app.providers.llm import OpenAICompatibleProvider, ProviderError
from pydantic import BaseModel

class Suite(BaseModel):
    cases: list[dict]

SYSTEM = """你是API测试设计师。只返回JSON对象 {"cases":[...]}。设计10至14条独立可执行用例，覆盖本组所有接口及边界，优先能发现业务错误的精确断言。每条格式为 {"title":"简短标题","method":"GET","path":"/实际数字路径","auth":false,"query":{},"body":null,"status":200,"checks":[["json_value","$.success",true],["json_exists","$.data.name",true]]}。path不含查询串，不用占位符。checks仅支持json_value精确相等、json_exists判断字段存在(boolean)、json_type类型(string/integer/array/object/boolean)，路径只用$.field或$.data[0].id等，不支持length、通配符。401无响应体，checks为空。业务失败也是HTTP 200且success=false、errorMsg为指定字符串，成功success=true。不要添加文档未给出的业务规则。不要提供任何URL、请求头、凭证或代码。"""
GROUPS = [
"""公开GET。/shop/{id} 存在则data为商铺，1名Shop1且area=East、avgPrice=50、openHours=9-5，2名Shop2且不返回这三个字段。0或负数报shop id is invalid，999报shop not found。/shop/of/type 必填typeId，current默认1，每页5条按id升序，类型1有商铺1到6，类型999无店，超页和无店返回空数组。typeId或current小于1分别报typeId must be greater than 0或current must be greater than 0。/voucher/{id} 普通券1状态status=2仍可查，不返回stock、beginTime、endTime，秒杀券2已经过期仍返回stock=4及起止时间，999报voucher not found。""",
"""公开GET /shop-type/list 按sort升序，三条记录sort分别1、1、2，同值顺序不保证，不返回createTime、updateTime。GET /user/me 需登录，否则401，登录时data仅有id=1、nickName=Alpha、icon=a.png。公开GET /blog/hot current默认1，每页10条，按liked降序后按id降序，id 1至4点赞1，5至12点赞2，超页空数组，current小于1报current must be greater than 0。公开GET /blog/{id} 返回作者name=Alpha，999报blog not found，0报blogId is invalid。笔记列表和详情都返回isLike，匿名始终false，auth=true用户只点赞笔记1。""",
"""以下三个接口必须登录，未登录401。每例从独立初始数据启动。POST /shop-type，body对象，name必填去空格后1至32字符否则报shop type name is invalid，已存在Food报shop type name already exists，sort非负否则报shop type sort is invalid，默认0。成功返回data含id、name、sort。DELETE /shop-type/{id}，1被引用报shop type has shops and cannot be deleted，3存在未引用可删，999不存在报shop type not found，0报shop type id is invalid。PUT /user/info body对象允许city最长64和introduce最长128，超长报user info is too long，成功只断言success。JSON字面量null返回HTTP400且success=false，errorMsg=Request body is invalid。"""
]

if __name__ == '__main__':
    root = Path('output/hmdp-deepseek-20261216')
    root.mkdir(parents=True, exist_ok=False)
    for i, task in enumerate(GROUPS, 1):
        provider = OpenAICompatibleProvider(base_url='https://api.deepseek.com', model='deepseek-flash',
            api_key_ref='env:DEEPSEEK_API_KEY', max_tokens=4800, timeout_seconds=100)
        # Bound each request before generation. 16k input and 4800 output at 2/8 CNY per million.
        if len((SYSTEM+task+json.dumps(Suite.model_json_schema())).encode()) > 12000:
            raise ValueError('Input budget exceeded')
        out = root / f'group-{i}.json'
        out.write_text('{"status":"started"}')
        try:
            suite = provider.complete(system=SYSTEM, user=task, response_model=Suite, thinking_mode='disabled')
        except ProviderError as exc:
            out.write_text(json.dumps({'status':'failed','category':exc.category,
                                       'usage':asdict(exc.call_info)}),encoding='utf-8')
            print('Attempt', i, type(exc).__name__, exc.category, flush=True)
            break
        usage = asdict(provider.last_call_info)
        out.write_text(json.dumps({'usage':usage, **suite.model_dump()},ensure_ascii=False,indent=2),encoding='utf-8')
        print(i,len(suite.cases),usage,flush=True)
        if usage['prompt_tokens'] is None or usage['completion_tokens'] is None or usage['prompt_tokens']>16000:
            break
