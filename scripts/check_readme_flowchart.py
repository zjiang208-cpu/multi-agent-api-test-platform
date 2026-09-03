"""Validate the README product-loop diagram contract without rendering Mermaid."""

from __future__ import annotations

from pathlib import Path
import re


README = Path(__file__).resolve().parents[1] / "README.md"


def _product_loop_block() -> str:
    text = README.read_text(encoding="utf-8")
    match = re.search(
        r"### 30 秒看懂闭环\s+```mermaid\s+(.*?)\s+```",
        text,
        flags=re.DOTALL,
    )
    if match is None:
        raise AssertionError("README 缺少 30 秒产品闭环 Mermaid 图")
    return match.group(1)


def main() -> None:
    graph = _product_loop_block()
    required_fragments = (
        "flowchart TB",
        'subgraph S1["① 需求理解"]',
        'subgraph S2["② 用例生成与修复"]',
        'subgraph S3["③ 安全执行与反馈"]',
        "Human Gate #1",
        "Human Gate #2",
        "Repair / Supplement Designer",
        "Final Validator",
        "Attempt + Retry Policy",
        "是：最多一次",
        "失败且可重试？",
        'G1 -- "是" --> D',
        'Q -- "是：最多一次" --> P',
        'Y -- "是" --> X',
        'Y -- "否：完成或不可重试" --> Z',
    )
    missing = [fragment for fragment in required_fragments if fragment not in graph]
    if missing:
        raise AssertionError(f"产品闭环图缺少关键节点或条件边: {missing}")
    if "flowchart LR" in graph:
        raise AssertionError("产品闭环图不能把全部阶段压成一条超长横线")
    if graph.count("direction LR") != 3:
        raise AssertionError("产品闭环图应包含三条横向泳道")
    print("README 产品闭环 Mermaid 门禁通过")


if __name__ == "__main__":
    main()
