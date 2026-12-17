"""Offline checks for the HMDP pilot. No provider calls or live database."""
import sys
from pathlib import Path

import pytest

from evals.migrate_hmdp_v1_3 import BASE, candidate

PILOT = Path(__file__).resolve().parents[2] / 'scripts/hmdp-audit'


@pytest.fixture
def pilot(monkeypatch):
    monkeypatch.syspath_prepend(str(PILOT))
    import platform_pilot
    return platform_pilot


def test_pending_candidate():
    if not (BASE/'manifest-v1.2.yaml').exists():
        pytest.skip('Local HMDP baseline unavailable')
    data = candidate()
    assert data['annotation_status']=='pending'
    points = {p['point_id']:p for op in data['operations'] for p in op['points']}
    required = points['USER-008-BOUNDARY-REQUIRED']['required_assertions']
    assert [a['expected'] for a in required]==[400,False,'Request body is invalid']
    sparse = points['SHOP-001-NULLABLE']['required_assertions']
    assert {a['path'] for a in sparse if a['type']=='json_exists' and a['expected'] is False}=={
        '$.data.area','$.data.avgPrice','$.data.openHours'}
    assert all(a['required'] for a in points['SHOP-001-POSITIVE']['required_assertions'])


def test_holdout_keeps_request_fields_out_of_response_assertions(pilot):
    from holdout import cases

    samples = list(cases())
    assert len(samples) == len({case.case_id for case, _ in samples}) == 9
    for case, _ in samples:
        paths = {a.path for a in case.assertions}
        assert not paths.intersection({"$.data.Authorization", "$.data.current", "$.data.name"})
        if case.case_id == "summary":
            exists = {a.path: a.expected for a in case.assertions if a.type == "json_exists"}
            assert exists == {"$.data.id": True, "$.data.nickName": True, "$.data.icon": True,
                              "$.data.phone": False, "$.data.password": False}
        if case.case_id.startswith("anonymous"):
            assert paths == {None, "$"}


def test_alignment_preserves_original(pilot):
    raw = dict(method='GET',path='/blog/1',title='author',body=None,query={},status=200,
               checks=[['json_value','$.data.author.name','Alpha']])
    case = pilot.convert(raw,'example')
    assert pilot.align_blog_contract(case).assertions[1].path=='$.data.name'
    assert case.assertions[1].path=='$.data.author.name'
    other = pilot.convert(dict(raw,path='/shop/1'),'other')
    assert pilot.align_blog_contract(other)==other


@pytest.mark.parametrize('path',['https://example.com','/blog/1?foo=1','/shop/../user','/user/login'])
def test_reject_unlisted_request(pilot,path):
    with pytest.raises(ValueError):
        pilot.convert(dict(method='GET',path=path,query={},body=None),'invalid')


def test_no_unreviewed_replay(pilot,tmp_path,monkeypatch):
    monkeypatch.setattr(pilot,'ROOT',tmp_path)
    folder=tmp_path/'output/hmdp-deepseek-20261216'
    folder.mkdir(parents=True)
    (folder/'group-1.json').write_text('{}',encoding='utf-8')
    with pytest.raises(ValueError,match='reviewed'):
        pilot.load_suite()
