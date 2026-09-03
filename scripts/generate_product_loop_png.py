"""Render the product-loop diagram to a high-resolution PNG for README display."""

from __future__ import annotations

from math import atan2, cos, sin, sqrt
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "diagrams" / "product-loop.png"
FONT = Path(r"C:\Windows\Fonts\msyh.ttc")
FONT_BOLD = Path(r"C:\Windows\Fonts\msyhbd.ttc")
SCALE = 2
WIDTH, HEIGHT = 1400, 1020

WHITE = "#ffffff"
LANE_FILL = "#f8fafc"
LANE_BORDER = "#cbd5e1"
TEXT = "#0f172a"
EDGE = "#64748b"
NORMAL_FILL, NORMAL_BORDER = "#eef2ff", "#6366f1"
DECISION_FILL, DECISION_BORDER = "#fff7ed", "#f59e0b"
REPAIR_FILL, REPAIR_BORDER = "#fef2f2", "#ef4444"
EXEC_FILL, EXEC_BORDER = "#ecfdf5", "#10b981"


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size * SCALE)


REGULAR = font(FONT, 16)
SMALL = font(FONT, 14)
LANE_TITLE = font(FONT_BOLD, 20)


def point(x: float, y: float) -> tuple[int, int]:
    return round(x * SCALE), round(y * SCALE)


def center_text(draw: ImageDraw.ImageDraw, x: float, y: float, lines: list[str], text_font: ImageFont.FreeTypeFont = REGULAR, spacing: int = 3) -> None:
    heights = []
    widths = []
    for line in lines:
        box = draw.textbbox((0, 0), line, font=text_font, stroke_width=0)
        widths.append(box[2] - box[0])
        heights.append(box[3] - box[1])
    total_height = sum(heights) + spacing * SCALE * max(0, len(lines) - 1)
    top = y * SCALE - total_height / 2
    for line, width, height in zip(lines, widths, heights):
        draw.text(
            (x * SCALE - width / 2, top),
            line,
            fill=TEXT,
            font=text_font,
            stroke_width=1 * SCALE,
            stroke_fill=WHITE,
        )
        top += height + spacing * SCALE


def edge_label(draw: ImageDraw.ImageDraw, x: float, y: float, label: str) -> None:
    box = draw.textbbox((0, 0), label, font=SMALL, stroke_width=0)
    draw.text(
        (x * SCALE - (box[2] - box[0]) / 2, y * SCALE - (box[3] - box[1]) / 2),
        label,
        fill="#334155",
        font=SMALL,
        stroke_width=3 * SCALE,
        stroke_fill=WHITE,
    )


def arrow(draw: ImageDraw.ImageDraw, points: list[tuple[float, float]]) -> None:
    scaled = [point(*item) for item in points]
    draw.line(scaled, fill=EDGE, width=2 * SCALE, joint="curve")
    x1, y1 = points[-2]
    x2, y2 = points[-1]
    angle = atan2(y2 - y1, x2 - x1)
    length = 10
    wing = 4
    tip = point(x2, y2)
    left = point(x2 - length * cos(angle) + wing * sin(angle), y2 - length * sin(angle) - wing * cos(angle))
    right = point(x2 - length * cos(angle) - wing * sin(angle), y2 - length * sin(angle) + wing * cos(angle))
    draw.polygon([tip, left, right], fill=EDGE)


def bezier(start: tuple[float, float], control1: tuple[float, float], control2: tuple[float, float], end: tuple[float, float], steps: int = 30) -> list[tuple[float, float]]:
    result = []
    for index in range(steps + 1):
        t = index / steps
        u = 1 - t
        result.append(
            (
                u**3 * start[0] + 3 * u**2 * t * control1[0] + 3 * u * t**2 * control2[0] + t**3 * end[0],
                u**3 * start[1] + 3 * u**2 * t * control1[1] + 3 * u * t**2 * control2[1] + t**3 * end[1],
            )
        )
    return result


def box(draw: ImageDraw.ImageDraw, x: float, y: float, width: float, height: float, fill: str, border: str, labels: list[str], data_label: str) -> None:
    draw.rounded_rectangle((x * SCALE, y * SCALE, (x + width) * SCALE, (y + height) * SCALE), radius=10 * SCALE, fill=fill, outline=border, width=2 * SCALE)
    center_text(draw, x + width / 2, y + height / 2, labels)


def diamond(draw: ImageDraw.ImageDraw, cx: float, cy: float, half_width: float, half_height: float, labels: list[str], data_label: str) -> None:
    vertices = [point(cx, cy - half_height), point(cx + half_width, cy), point(cx, cy + half_height), point(cx - half_width, cy)]
    draw.polygon(vertices, fill=DECISION_FILL, outline=DECISION_BORDER)
    draw.line(vertices + [vertices[0]], fill=DECISION_BORDER, width=2 * SCALE, joint="curve")
    center_text(draw, cx, cy, labels)


def main() -> None:
    image = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), WHITE)
    draw = ImageDraw.Draw(image)

    for y, height in ((20, 250), (320, 300), (670, 300)):
        draw.rounded_rectangle((40 * SCALE, y * SCALE, 1360 * SCALE, (y + height) * SCALE), radius=12 * SCALE, fill=LANE_FILL, outline=LANE_BORDER, width=2 * SCALE)
    for title, y in (("① 需求理解", 54), ("② 用例生成与修复", 354), ("③ 安全执行与反馈", 704)):
        center_text(draw, 700, y, [title], LANE_TITLE)

    # Lane 1 edges and nodes.
    arrow(draw, [(230, 148), (270, 148)])
    arrow(draw, [(460, 148), (500, 148)])
    arrow(draw, [(710, 148), (720, 148)])
    arrow(draw, [(880, 148), (940, 148)])
    edge_label(draw, 910, 128, "否：暂停")
    arrow(draw, bezier((800, 202), (800, 300), (160, 280), (160, 400)))
    edge_label(draw, 520, 292, "是")
    box(draw, 70, 116, 160, 64, NORMAL_FILL, NORMAL_BORDER, ["需求输入"], "需求输入")
    box(draw, 270, 116, 190, 64, NORMAL_FILL, NORMAL_BORDER, ["接口与 Evidence"], "接口与 Evidence")
    box(draw, 500, 116, 210, 64, NORMAL_FILL, NORMAL_BORDER, ["NLU：规则 / 测试点"], "NLU：规则 / 测试点")
    diamond(draw, 800, 148, 80, 54, ["Human Gate #1", "需求确认通过？"], "Human Gate #1")
    box(draw, 940, 116, 230, 64, REPAIR_FILL, REPAIR_BORDER, ["需求快照待修订"], "需求快照待修订")

    # Lane 2 edges and nodes.
    arrow(draw, [(240, 432), (280, 432)])
    arrow(draw, [(440, 432), (460, 432)])
    arrow(draw, bezier((600, 432), (680, 390), (750, 390), (820, 432)))
    edge_label(draw, 700, 398, "否")
    arrow(draw, bezier((600, 432), (625, 470), (650, 484), (690, 505)))
    edge_label(draw, 625, 481, "是：最多一次")
    arrow(draw, bezier((820, 544), (820, 480), (915, 500), (915, 464)))
    arrow(draw, [(1010, 432), (1020, 432)])
    arrow(draw, [(1160, 432), (1190, 432)])
    edge_label(draw, 1175, 412, "否：停止")
    arrow(draw, bezier((1090, 484), (1090, 630), (170, 620), (170, 760)))
    edge_label(draw, 610, 638, "是")
    box(draw, 80, 400, 160, 64, NORMAL_FILL, NORMAL_BORDER, ["Designer", "生成草稿"], "Designer")
    box(draw, 280, 400, 160, 64, NORMAL_FILL, NORMAL_BORDER, ["Reviewer", "语义审查"], "Reviewer")
    diamond(draw, 530, 432, 70, 52, ["发现缺口？"], "发现缺口？")
    box(draw, 560, 505, 260, 78, REPAIR_FILL, REPAIR_BORDER, ["Repair / Supplement", "Designer", "按规格补例"], "Repair / Supplement Designer")
    box(draw, 820, 400, 190, 64, NORMAL_FILL, NORMAL_BORDER, ["Final Case Assembly /", "Validator", "最终用例组装与校验"], "Final Case Assembly / Validator")
    diamond(draw, 1090, 432, 70, 52, ["Final Cases", "可执行？"], "Final Cases")
    box(draw, 1190, 400, 150, 64, REPAIR_FILL, REPAIR_BORDER, ["记录原因"], "记录原因")

    # Lane 3 edges and nodes.
    arrow(draw, [(245, 810), (340, 810)])
    edge_label(draw, 292, 790, "是")
    arrow(draw, [(170, 860), (170, 875)])
    edge_label(draw, 235, 866, "否：暂停")
    arrow(draw, [(520, 810), (570, 810)])
    arrow(draw, [(790, 810), (855, 810)])
    arrow(draw, bezier((930, 865), (930, 930), (430, 930), (430, 842)))
    edge_label(draw, 680, 922, "是")
    arrow(draw, [(1005, 810), (1100, 810)])
    edge_label(draw, 1052, 790, "否：完成或不可重试")
    diamond(draw, 170, 810, 75, 50, ["Human Gate #2", "执行授权？"], "Human Gate #2")
    box(draw, 75, 875, 190, 56, REPAIR_FILL, REPAIR_BORDER, ["执行保持待授权"], "执行保持待授权")
    box(draw, 340, 778, 180, 64, EXEC_FILL, EXEC_BORDER, ["确定性 HTTP", "执行"], "确定性 HTTP 执行")
    box(draw, 570, 778, 220, 64, EXEC_FILL, EXEC_BORDER, ["Attempt + Retry Policy"], "Attempt + Retry Policy")
    diamond(draw, 930, 810, 75, 55, ["失败且可重试？"], "失败且可重试？")
    box(draw, 1100, 778, 240, 64, EXEC_FILL, EXEC_BORDER, ["断言 / 报告", "基线对比"], "断言 / 报告 / 基线对比")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUTPUT, format="PNG", optimize=True, dpi=(144, 144))
    print(f"已生成 {OUTPUT} ({image.width}x{image.height})")


if __name__ == "__main__":
    main()
