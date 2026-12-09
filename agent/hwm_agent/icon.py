"""托盘 / 程序图标（Pillow 运行时绘制，几何图形，无文字、无 emoji）。

设计：深灰底板 ``#141a21`` + 钢蓝 ``#4d8fc4`` 三根柱状条，与监控端设计规范一致。
``agent/assets/hwm.ico`` 由 ``agent/make_icon.py``（构建脚本调用）生成，
同时被 PyInstaller（exe 图标）和 Inno Setup（安装包图标）引用。
"""

from __future__ import annotations

from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - Pillow 是硬依赖，此处仅为可读性
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

BACKGROUND = "#141a21"
ACCENT = "#4d8fc4"
ACCENT_DIM = "#2f5d80"

#: 三根柱子的相对高度（占画布比例），左低右高，表达"负载"
_BAR_HEIGHTS = (0.34, 0.50, 0.66)


def draw_icon(size: int = 256) -> "Image.Image":
    """绘制应用图标，返回 RGBA 图像。"""
    if Image is None or ImageDraw is None:  # pragma: no cover
        raise RuntimeError("绘制图标需要 Pillow，请先安装 pillow")

    scale = 4  # 先放大绘制再缩小，边缘更干净
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    margin = round(canvas * 0.06)
    radius = round(canvas * 0.17)
    draw.rounded_rectangle(
        [margin, margin, canvas - margin - 1, canvas - margin - 1],
        radius=radius,
        fill=BACKGROUND,
    )

    # 三根柱子：底部对齐，间距均匀
    bar_width = canvas * 0.135
    gap = canvas * 0.075
    total_width = bar_width * 3 + gap * 2
    start_x = (canvas - total_width) / 2
    baseline = canvas * 0.755

    for index, ratio in enumerate(_BAR_HEIGHTS):
        height = canvas * ratio
        left = start_x + index * (bar_width + gap)
        right = left + bar_width
        top = baseline - height
        draw.rounded_rectangle(
            [left, top, right, baseline],
            radius=max(1, round(canvas * 0.022)),
            fill=ACCENT if index == 2 else ACCENT_DIM,
        )

    # 底部基线，让三根柱子"落在"同一条基座上
    line_y = baseline + canvas * 0.035
    draw.line(
        [(start_x, line_y), (start_x + total_width, line_y)],
        fill=ACCENT_DIM,
        width=max(1, round(canvas * 0.018)),
    )

    return image.resize((size, size), Image.LANCZOS)


def write_ico(path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> Path:
    """生成多尺寸 .ico 文件（供 exe 与安装包使用）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = draw_icon(256)
    image.save(str(path), format="ICO", sizes=[(s, s) for s in sizes])
    return path
