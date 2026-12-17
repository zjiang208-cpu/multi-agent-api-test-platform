"""Conservative, operation-scoped hints for the semantic reviewer."""
import re
from collections.abc import Iterable

from app.models.cases import TestCase
from app.models.contracts import OperationContract


def markdown_response_paths(lines: list[str]) -> list[str]:
    """Partial business-field tables are hints only, never closed schemas."""
    fields = []
    response = table = False
    for line in lines:
        if re.match(r"^\s*#{1,6}\s", line):
            response = bool(re.search(r"成功响应数据|响应字段|response fields", line, re.I))
            table = False
        elif response and line.strip().startswith("|"):
            cell = line.strip().split("|")[1].strip().strip(chr(96))
            if cell in ("字段", "字段名", "field"):
                table = True
            elif table and re.fullmatch(r"[A-Za-z_]\w{0,99}", cell):
                fields.append("$.data." + cell)
        else:
            table = False
    return list(dict.fromkeys(fields))[:100]


def _verdict(schema, path):
    """True = declared, False = explicitly forbidden, None = unknown."""
    for name, index in re.findall(r"\.([\w-]+)|\[(\d+)\]", path[1:]):
        if not isinstance(schema, dict) or any(k in schema for k in (
            "$ref", "allOf", "anyOf", "oneOf", "patternProperties", "if", "not"
        )):
            return None
        if index:
            schema = schema.get("items")
        else:
            props = schema.get("properties")
            if not isinstance(props, dict) or name not in props:
                return False if schema.get("additionalProperties") is False else None
            schema = props[name]
    return True if isinstance(schema, dict) else None


def path_audit(case: TestCase, operation: OperationContract) -> tuple[set[str], list[str]]:
    blocked, notes = set(), []
    codes = {a.expected for a in case.assertions if a.type == "status_code"
             and a.operator in (None, "=", "==", "eq", "equals") and type(a.expected) is int}
    if len(codes) != 1:
        return blocked, notes
    responses = [r.schema_definition for r in operation.responses if r.status_code in codes]
    fields = operation.contract_metadata.get("response_field_hints", [])
    for a in case.assertions:
        path = a.path or ""
        if (not a.type.startswith("json_") or (a.type == "json_exists" and a.expected is False)
                or not re.fullmatch(r"\$(?:\.[\w-]+|\[\d+\])+", path)):
            continue
        verdicts = [_verdict(schema, path) for schema in responses]
        if verdicts and all(v is False for v in verdicts):
            blocked.add(a.assertion_id)
            notes.append(f"{case.case_id}/{a.assertion_id}：响应契约明确排除 {path}")
        elif (True not in verdicts and codes == {200} and isinstance(fields, list)
              and path.startswith("$.data.") and path.count(".") > 2 and "[" not in path):
            candidate = "$.data." + path.rsplit(".", 1)[1]
            if candidate in fields:
                notes.append(f"{case.case_id}/{a.assertion_id}：请核对 {path}，响应字段表提示 {candidate}")
    return blocked, notes


def readback_plan(operation: OperationContract, catalog: Iterable[OperationContract]) -> list[str]:
    """Suggest catalogued reads only. Never issue requests or expand approval scope."""
    if operation.method not in {"POST","PUT","PATCH","DELETE"} or operation.contract_metadata.get("read_only"):
        return []
    base = re.sub(r"/\{[^/]+\}$", "", operation.path.rstrip("/"))
    if not base:
        return []
    plans = []
    for item in catalog:
        if (item.method != "GET" or item.runtime_session_id != operation.runtime_session_id
                or not re.fullmatch(re.escape(base) + r"(?:/list|/\{[^/]+\})?", item.path)):
            continue
        target = "检查已删除记录不再可见" if operation.method == "DELETE" else "按记录标识核对写入后的字段"
        if operation.method == "POST" and "{" in item.path:
            continue
        plans.append(f"跨接口候选：先读 {item.operation_key} 建立基线，执行 {operation.operation_key} 后"
                     f"再次读取，{target}。清理仅限测试数据。")
    return sorted(set(plans))[:3]
