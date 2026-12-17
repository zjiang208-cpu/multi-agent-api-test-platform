"""Independent hand-written contracts. No model, external data or production credentials."""
import secrets

import httpx

from platform_pilot import HttpExecutor, ProjectSettings, TestCase
from app.models.testpoints import TestPoint
from app.workflow.assertion_rules import enrich_case_assertions


def cases():
    # id, path, query, use session, action, expected result, HTTP, exact JSON values
    for key, path, query, auth, action, expected, status, values in [
        ("search", "/shop/of/name", {"name": " Shop2 "}, False, "请求包含 name 参数",
         "success=true，data 为数组", 200, {"data.length": 1, "data[0].name": "Shop2"}),
        ("no-match", "/shop/of/name", {"name": "Missing"}, False, "提供 name 查询",
         "success=true，data 为空数组", 200, {}),
        ("page-zero", "/shop/of/name", {"current": 0}, False, "提供 current 参数",
         "success=false，errorMsg=current must be greater than 0", 200, {}),
        ("summary", "/user/2", {}, True, "请求头包含 Authorization",
         "success=true，data 包含 id、nickName 和 icon，不含 phone 和 password", 200,
         {"data.id": 2, "data.nickName": "Beta"}),
        ("missing", "/user/999", {}, True, "携带有效会话",
         "success=false，errorMsg=user not found", 200, {}),
        ("anonymous", "/user/2", {}, False, "不提供 Authorization",
         "未登录", 401, {}),
        ("defaults", "/user/info/2", {}, True, "使用有效会话",
         "success=true，data 不返回创建时间和更新时间", 200,
         {"data.userId": 2, "data.fans": 0, "data.followee": 0}),
        ("missing-info", "/user/info/999", {}, True, "查询不存在的用户",
         "success=false，errorMsg=user not found", 200, {}),
        ("anonymous-info", "/user/info/2", {}, False, "请求未提供 Authorization",
         "未登录", 401, {}),
    ]:
        common = dict(requirement_id=key, title=key, category="contract", evidence_refs=[key])
        point = TestPoint(**common, point_id=key, action=action, expected_result=expected)
        checks = [dict(type="status_code", expected=status)]
        if status == 401:
            checks.append(dict(type="json_exists", path="$", expected=False))
        checks.extend(dict(type="json_value", path="$." + field, expected=value)
                      for field, value in values.items())
        case = TestCase(**common, case_id=key, test_point_ids=[key], steps=[action],
                        expected_behavior=expected, request=dict(method="GET", path=path, query_params=query),
                        assertions=[dict(check, assertion_id=f"{key}-{i}", evidence_refs=[key])
                                    for i, check in enumerate(checks)])
        yield enrich_case_assertions(case, [point]), auth


async def replay(port, redis, variant):
    settings = ProjectSettings(sut_target={"base_url": f"http://127.0.0.1:{port}"})
    token = secrets.token_hex(24)
    session = "login:token:" + token
    redis("HSET", session, "id", "1", "nickName", "Alpha", "icon", "a.png")
    rows = []
    try:
        redis("EXPIRE", session, "300")
        for case, auth in cases():
            runner = HttpExecutor(max_attempts=1, auth_token=token if auth else None,
                                  transport=httpx.AsyncHTTPTransport(trust_env=False))
            result = await runner.execute(case, settings)
            if result.status_code is None or len(result.assertion_results) != len(case.assertions):
                raise RuntimeError(f"Incomplete execution for {case.case_id}")
            rows.append(dict(id=case.case_id, status=result.status, http=result.status_code,
                             checks=len(case.assertions),
                             failed=[a.path or a.type for a in result.assertion_results if not a.passed]))
    finally:
        redis("DEL", session)
    failures = {r["id"]: r["failed"] for r in rows if r["status"] != "passed"}
    expected = {
        "control": {},
        "search-filter": {"search": ["$.data.length", "$.data[0].name"], "no-match": ["$.data.length"]},
        "profile-default": {"defaults": ["$.data.fans"]},
    }
    if failures != expected[variant]:
        raise RuntimeError(f"Unexpected {variant} failures: {failures}")
    print(variant, len(rows), "cases", failures)
    return dict(variant=variant, cases=rows)
