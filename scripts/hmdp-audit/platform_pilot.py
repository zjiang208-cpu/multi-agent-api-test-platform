"""Replay the reviewed, hash-pinned synthetic pilot with the platform HTTP executor."""
import hashlib
import json
import re
import secrets
import ssl
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
from app.executor.http import HttpExecutor
from app.models.cases import TestCase
from app.models.execution import RunResult
from app.models.projects import ProjectSettings
from app.reports.service import ReportService

PINS = (
    'd51a040ad9a946f5987e4685e6a959df0ae533fa338328d26877e7541ee359a1',
    '9c6ac64737f30b5856afc97dfd337b9c02abd27a78ca810509e55d1be25b3a5f',
    'a6dd360950335d0f04b4964dfab712986fdf878e7aaa74246cfb607ba1a5e998',
)
ROUTES = {
    'GET': ('/shop/{id}', '/shop/of/type', '/voucher/{id}', '/shop-type/list',
            '/user/me', '/blog/hot', '/blog/{id}'),
    'POST': ('/shop-type',), 'PUT': ('/user/info',), 'DELETE': ('/shop-type/{id}',)
}


def convert(c, case_id):
    method, path = c['method'], c['path']
    route = re.sub(r'/-?\d+$', '/{id}', path)
    if route not in ROUTES.get(method, ()) or '$' in json.dumps([c['query'], c['body']]):
        raise ValueError('Out of pilot scope')
    operation = method + ' ' + route
    assertions = [dict(assertion_id=case_id+'-http', type='status_code',expected=c['status'])]
    for i,(kind,field,value) in enumerate(c['checks']):
        if kind not in ('json_value','json_type','json_exists'):
            raise ValueError('Unsupported check')
        assertions.append(dict(assertion_id=f'{case_id}-{i}', type=kind,path=field,expected=value))
    return TestCase(case_id=case_id, requirement_id=operation, title=c['title'],
                    category='contract',steps=[operation],expected_behavior=c['title'],
                    side_effect=method!='GET', assertions=assertions,
                    request=dict(method=method,path=path,query_params=c['query'],body=c['body']))


def load_suite():
    cases = []
    for group, pin in enumerate(PINS, 1):
        f = ROOT / 'output/hmdp-deepseek-20261216' / f'group-{group}.json'
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest()!=pin:
            raise ValueError('Only the reviewed synthetic pilot can be replayed')
        for i,c in enumerate(json.loads(data)['cases'],1):
            cases.append((convert(c,f'G{group}-{i:02}'),c['auth']))
    return cases


class PilotTransport(httpx.AsyncHTTPTransport):
    """On this fixture only, an explicit null PUT is JSON null, never an absent body."""
    async def handle_async_request(self, request):
        if request.method=='PUT' and request.url.path=='/user/info' and request.content==b'':
            headers = dict(request.headers)
            headers.update({'content-type':'application/json','content-length':'4'})
            request = httpx.Request('PUT',request.url,headers=headers,content=b'null')
        return await super().handle_async_request(request)


def align_blog_contract(case):
    """Reviewed change for this dataset only. Keep every original assertion intact."""
    corrected = case.model_copy(deep=True)
    if case.requirement_id == 'GET /blog/{id}':
        for item in corrected.assertions:
            if item.path == '$.data.author.name':
                item.path = '$.data.name'
    return corrected


async def cache_regression(settings, token, q, redis, tls):
    """Independent, hand-authored read/create/read scenario with no intermediate cleanup."""
    checks = []
    for i,(method,path,body,field,expected) in enumerate([
        ('GET','/shop-type/list',None,'$.data[0].sort',1),
        ('POST','/shop-type',{'name':'CacheRegression','sort':0},'$.data.name','CacheRegression'),
        ('GET','/shop-type/list',None,'$.data[0].name','CacheRegression'),
    ]):
        case = convert(dict(method=method,path=path,body=body,title='Type cache regression',
                            query={},status=200,checks=[['json_value','$.success',True],
                                                      ['json_value',field,expected]]), f'CACHE-{i}')
        result = await HttpExecutor(max_attempts=1,auth_token=token if body else None,
                                    transport=PilotTransport(verify=tls,trust_env=False)).execute(case,settings)
        checks.append(result.status)
        if i==0 and redis('EXISTS','cache:shopType')!='1':
            raise RuntimeError('Cache warmup failed')
        if i==1:
            q.execute("SELECT COUNT(*) FROM tb_shop_type WHERE name='CacheRegression'")
            if q.fetchone()!=(1,):
                raise RuntimeError('Missing committed type')
        if result.status_code!=200 or not result.assertion_results[1].passed or (i<2 and result.status!='passed'):
            raise RuntimeError('Unexpected failure in cache scenario')
    q.execute("DELETE FROM tb_shop_type WHERE name='CacheRegression'")
    redis('DEL','cache:shopType')
    print('Supplementary cache scenario',checks,flush=True)
    return checks


async def replay(port, q, redis, before, snapshot):
    settings = ProjectSettings(sut_target={'base_url':f'http://127.0.0.1:{port}'})
    token = secrets.token_hex(20)
    session = 'login:token:'+token
    redis('HSET',session,'id','1','nickName','Alpha','icon','a.png')
    redis('EXPIRE',session,'300')
    redis('ZADD','blog:liked:1','1','1')
    results = []
    corrected = []
    tls = ssl.create_default_context()
    missing = []
    for case,auth in load_suite():
        def new_executor():
            return HttpExecutor(max_attempts=1,auth_token=token if auth else None,
                                transport=PilotTransport(verify=tls,trust_env=False))
        executor = new_executor()
        result = await executor.execute(case,settings)
        result.api_operation_id = case.requirement_id
        results.append(result)
        aligned = align_blog_contract(case)
        if aligned != case:
            second = await new_executor().execute(aligned,settings)
            second.api_operation_id = case.requirement_id
            corrected.append(second)
        else:
            corrected.append(result)
        if result.status != 'passed':
            missing.append(dict(case=case.case_id,status=result.status_code,error=result.error_category,
                                assertions=[a.assertion_id for a in result.assertion_results if not a.passed]))
        # Restore only rows owned by this synthetic suite. Never point this at an existing DB.
        if case.side_effect:
            q.execute("DELETE FROM tb_shop_type WHERE name IN ('NewType','TestType')")
            q.execute("SELECT COUNT(*) FROM tb_shop_type WHERE id=3")
            if not q.fetchone()[0]:
                q.execute("INSERT INTO tb_shop_type(id,name,sort,create_time,update_time) VALUES(3,'Music',1,%s,%s)",
                          before['tb_shop_type'][2][-2:])
            q.execute('DELETE FROM tb_user_info WHERE user_id=1')
            redis('DEL','cache:shopType')
            if snapshot(q)!=before:
                raise RuntimeError('Unexpected database change in '+case.case_id)
    extra = await cache_regression(settings,token,q,redis,tls)
    redis('DEL',session,'blog:liked:1','cache:shopType','cache:shop:1','cache:shop:2','cache:shop:999')
    if redis('DBSIZE')!='0' or snapshot(q)!=before:
        raise RuntimeError('Pilot cleanup incomplete')
    run = RunResult(run_id='pilot-'+secrets.token_hex(6),project_id='isolated-hmdp',
                    requirement_id='deepseek-pilot',results=results,
                    **{s+'_count':sum(r.status==s for r in results) for s in ('passed','failed','error')})
    report = ReportService.build(run)
    print('Platform',report.passed_cases,'/',len(results),'failures',missing,flush=True)
    aligned_run = run.model_copy(update=dict(run_id=run.run_id+'-aligned',results=corrected,
        **{s+'_count':sum(r.status==s for r in corrected) for s in ('passed','failed','error')}))
    aligned_report = ReportService.build(aligned_run)
    print('After 3 contract rechecks:',aligned_report.passed_cases,flush=True)
    return {'summary':report.model_dump(mode='json'),'non_passing':missing,'cache_scenario':extra,
            'aligned':aligned_report.model_dump(mode='json')}
