"""Produce a pending HMDP candidate, preserving the verified historical manifest."""
import copy
from pathlib import Path
import yaml
from evals.models import EvalDatasetManifest

BASE = Path(__file__).parent / 'datasets/baseline_v1'


def candidate():
    payload = yaml.safe_load((BASE / 'manifest-v1.2.yaml').read_text(encoding='utf-8'))
    if payload['version'] != '1.2.0':
        raise ValueError('Expected 1.2.0')
    payload.update(version='1.3.0', annotation_status='pending',
                   notes='隔离环境候选。商铺完整与空列分组，资料 JSON null 按 400。待独立复核。')
    ops = {op['operation_id']: op for op in payload['operations']}
    shop = ops['get-shop-id']
    user = ops['put-user-info']
    shop['annotation_status'] = user['annotation_status'] = 'pending'
    points = {p['point_id']:p for op in payload['operations'] for p in op['points']}
    complete = points['SHOP-001-POSITIVE']
    complete['description'] = '完整商铺查询成功，检查全部契约字段的类型。'
    sparse = copy.deepcopy(complete)
    sparse.update(point_id='SHOP-001-NULLABLE', category='contract',
                  description='三个可空列均为 NULL 时，成功响应省略对应字段，其他字段仍需验证。')
    for point,condition,ref in [(complete,'均非 NULL','shop-complete'),(sparse,'均为 NULL','shop-sparse')]:
        desc = f'准备正整数 ID 的商铺，area、avg_price、open_hours {condition}。'
        point['preconditions'] = [desc]
        point['fixture_requirements'] = [dict(reference=ref,kind='database',description=desc,
                                               resolution='manual_setup',token=None)]
    for a in sparse['required_assertions']:
        a['assertion_id'] = a['assertion_id'].replace('SHOP-001-POSITIVE','SHOP-001-NULLABLE')
        if a['path'] in ('$.data.area','$.data.avgPrice','$.data.openHours'):
            a.update(type='json_exists',expected=False)
    shop['points'].insert(shop['points'].index(complete)+1,sparse)
    null = points['USER-008-BOUNDARY-REQUIRED']
    null['description'] = '已登录，提交 JSON 字面量 null，绑定阶段返回 HTTP 400。'
    null['fixture_requirements'][0]['description'] = '有效会话，application/json，正文为四字节 null，不是空体。'
    for a in null['required_assertions']:
        if a['type']=='status_code':
            a['expected']=400
        elif a['path']=='$.errorMsg':
            a['expected']='Request body is invalid'
    EvalDatasetManifest.model_validate(payload)
    return payload


if __name__ == '__main__':
    with (BASE/'manifest-v1.3-candidate.yaml').open('x',encoding='utf-8') as f:
        yaml.safe_dump(candidate(),f,allow_unicode=True,sort_keys=False)
