"""Validate the README product-loop PNG and its editable Mermaid source."""

from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
SOURCE = ROOT / "docs" / "diagrams" / "product-loop.mmd"
PNG = ROOT / "docs" / "diagrams" / "product-loop.png"


def _product_loop_section(text: str) -> str:
    match = re.search(
        r"### 30 秒看懂闭环\s+(.*?)(?=\n### 场景一)",
        text,
        flags=re.DOTALL,
    )
    if match is None:
        raise AssertionError("README 缺少 30 秒产品闭环展示区")
    return match.group(1)


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
        raise AssertionError("product-loop.png 不是合法 PNG 文件")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def main() -> None:
    readme = README.read_text(encoding="utf-8")
    section = _product_loop_section(readme)
    if 'docs/diagrams/product-loop.png' not in section:
        raise AssertionError("README 必须直接展示固定布局的 product-loop.png")
    if "product-loop.svg" in section or "```mermaid" in section:
        raise AssertionError("README 展示区应直接使用 PNG，不依赖 SVG 或 Mermaid 自动布局")

    if not SOURCE.exists():
        raise AssertionError("缺少可维护的 product-loop.mmd 源文件")
    source = SOURCE.read_text(encoding="utf-8")
    source_fragments = (
        "flowchart TB",
        'subgraph S1["① 需求理解"]',
        'subgraph S2["② 用例生成与修复"]',
        'subgraph S3["③ 安全执行与反馈"]',
        "Human Gate #1",
        "Human Gate #2",
        "Repair / Supplement Designer",
        "Final Case Assembly",
        "Validator",
        "最终用例组装与校验",
        "Attempt + Retry Policy",
        "是：最多一次",
        "失败且可重试？",
        'G1 -- "是" --> D',
        'Q -- "是：最多一次" --> P',
        'Y -- "是" --> X',
        'Y -- "否：完成或不可重试" --> Z',
    )
    missing_source = [fragment for fragment in source_fragments if fragment not in source]
    if missing_source:
        raise AssertionError(f"Mermaid 源文件缺少关键节点或条件边: {missing_source}")

    if not PNG.exists():
        raise AssertionError("缺少 README 展示用的 product-loop.png")
    width, height = _png_dimensions(PNG.read_bytes())
    if width < 2400 or height < 1700:
        raise AssertionError(f"PNG 分辨率不足: {width}x{height}，需要至少 2400x1700")
    print(f"README 产品闭环 PNG 展示门禁通过（{width}x{height}）")


if __name__ == "__main__":
    main()
