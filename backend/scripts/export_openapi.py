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

        contract = app.openapi()

    output.write_text(
        json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"已导出 OpenAPI 契约：{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
