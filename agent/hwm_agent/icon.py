"""托盘 / 程序图标（Pillow 运行时绘制，几何图形，无文字、无 emoji）。

设计：浅色主题，白色圆角底板 + 品牌蓝三根柱状条，与监控端 favicon、
顶栏 BrandMark 的视觉语言一致。``agent/assets/hwm.ico`` 由
``agent/make_icon.py``（构建脚本调用）生成，同时被 PyInstaller（exe 图标）
和 Inno Setup（安装包图标）引用。
"""

from __future__ import annotations

from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - Pillow 是硬依赖，此处仅为可读性
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

BACKGROUND = "#ffffff"
BORDER = "#d8e0eb"
ACCENT = "#2563eb"
ACCENT_MID = "#7a9df3"
ACCENT_DIM = "#b8cdf9"

#: 与 favicon.svg 相同的 32 单位网格：x、柱高、颜色；底部基线为 y=25
_BAR_SPECS = (
    (7, 7, ACCENT_DIM),
    (14, 12, ACCENT_MID),
    (21, 18, ACCENT),
)


def draw_icon(size: int = 256) -> "Image.Image":
    """绘制浅色应用图标，返回 RGBA 图像。"""
    if Image is None or ImageDraw is None:  # pragma: no cover
        raise RuntimeError("绘制图标需要 Pillow，请先安装 pillow")

    scale = 4  # 先放大绘制再缩小，边缘更干净
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # 整块白色圆角底板（与 favicon 的 32×32、rx=6 对齐）
    radius = round(canvas * 6 / 32)
    border = max(1, round(canvas / 128))
    draw.rounded_rectangle(
        [0, 0, canvas - 1, canvas - 1],
        radius=radius,
        fill=BACKGROUND,
        outline=BORDER,
        width=border,
    )

    # 三根柱子：底部对齐，左低右高，使用 favicon 的比例
    unit = canvas / 32
    for x, height, color in _BAR_SPECS:
        left = x * unit
        top = (25 - height) * unit
        right = (x + 4) * unit
        bottom = 25 * unit
        draw.rounded_rectangle(
            [left, top, right, bottom],
            radius=max(1, round(unit * 1.1)),
            fill=color,
        )

    return image.resize((size, size), Image.LANCZOS)


def write_ico(path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> Path:
    """生成多尺寸 .ico 文件（供 exe 与安装包使用）。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image = draw_icon(256)
    image.save(str(path), format="ICO", sizes=[(s, s) for s in sizes])
    return path
