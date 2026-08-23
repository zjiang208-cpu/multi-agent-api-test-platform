from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="导出 FastAPI OpenAPI 契约，不启动服务也不调用 LLM。"
    )
    parser.add_argument("--output", required=True, type=Path, help="OpenAPI JSON 输出路径")
    return parser.parse_args()


def _replace_schema_refs(value: object, replacements: dict[str, str]) -> object:
    if isinstance(value, dict):
        result: dict[object, object] = {}
        for key, item in value.items():
            if key == "$ref" and isinstance(item, str):
                result[key] = replacements.get(item, item)
            else:
                result[key] = _replace_schema_refs(item, replacements)
        return result
    if isinstance(value, list):
        return [_replace_schema_refs(item, replacements) for item in value]
    return value


def normalize_openapi_contract(contract: dict[str, object]) -> dict[str, object]:
    """统一不同 FastAPI 版本对等价输入输出模型的 schema 命名。"""
    components = contract.get("components")
    if not isinstance(components, dict):
        return contract
    schemas = components.get("schemas")
    if not isinstance(schemas, dict):
        return contract

    pairs: dict[str, dict[str, str]] = {}
    for schema_name in schemas:
        if not isinstance(schema_name, str):
            continue
        if schema_name.endswith("-Input"):
            pairs.setdefault(schema_name[:-6], {})["input"] = schema_name
        elif schema_name.endswith("-Output"):
            pairs.setdefault(schema_name[:-7], {})["output"] = schema_name

    replacements: dict[str, str] = {}
    equivalent_pairs: list[tuple[str, str, str]] = []
    equivalent_bases: set[str] = set()
    while True:
        changed = False
        for base_name in sorted(pairs):
            pair = pairs[base_name]
            input_name = pair.get("input")
            output_name = pair.get("output")
            if (
                base_name in schemas
                or base_name in equivalent_bases
                or input_name is None
                or output_name is None
                or input_name not in schemas
                or output_name not in schemas
            ):
                continue
            normalized_input = _replace_schema_refs(schemas[input_name], replacements)
            normalized_output = _replace_schema_refs(schemas[output_name], replacements)
            if normalized_input != normalized_output:
                continue
            equivalent_pairs.append((base_name, input_name, output_name))
            equivalent_bases.add(base_name)
            base_ref = f"#/components/schemas/{base_name}"
            replacements[f"#/components/schemas/{input_name}"] = base_ref
            replacements[f"#/components/schemas/{output_name}"] = base_ref
            changed = True
        if not changed:
            break

    if not equivalent_pairs:
        return contract

    replacements = {
        f"#/components/schemas/{schema_name}": f"#/components/schemas/{base_name}"
        for base_name, input_name, output_name in equivalent_pairs
        for schema_name in (input_name, output_name)
    }
    normalized_contract = _replace_schema_refs(contract, replacements)
    normalized_components = normalized_contract["components"]
    assert isinstance(normalized_components, dict)
    normalized_schemas = normalized_components["schemas"]
    assert isinstance(normalized_schemas, dict)

    for base_name, input_name, output_name in equivalent_pairs:
        normalized_schemas[base_name] = _replace_schema_refs(schemas[input_name], replacements)
        normalized_schemas.pop(input_name, None)
        normalized_schemas.pop(output_name, None)
    return normalized_contract

def main() -> int:
    args = parse_args()
    output = args.output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="api-contract-") as data_dir:
        os.environ["AI_TEST_DATA_DIR"] = data_dir
        os.environ["AI_TEST_LLM_ENABLED"] = "false"
        os.environ.pop("DEEPSEEK_API_KEY", None)
        os.environ.pop("OPENAI_API_KEY", None)
        from app.main import app

        contract = normalize_openapi_contract(app.openapi())

    output.write_text(
        json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"已导出 OpenAPI 契约：{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
