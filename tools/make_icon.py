"""生成应用图标：assets/icon.png（1024）、icon.ico、icon.icns。

只依赖 Pillow；icns 用 macOS 自带 iconutil 生成，其他平台跳过。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
SIZE = 1024


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def draw_icon(size: int = SIZE) -> Image.Image:
    """圆角方块 + 蓝紫渐变 + 两条白色“被涂掉的横线”。"""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    radius = int(size * 0.225)

    # 渐变底
    gradient = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(gradient)
    top, bottom = (91, 124, 250), (56, 92, 214)
    for y in range(size):
        draw.line([(0, y), (size, y)], fill=_lerp(top, bottom, y / max(1, size - 1)) + (255,))

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    image.paste(gradient, (0, 0), mask)

    # 内部留白：两行“文档”，中间一条被打码的黑条
    draw = ImageDraw.Draw(image)
    pad = int(size * 0.205)
    top = int(size * 0.245)
    line_h = int(size * 0.082)
    gap = int(size * 0.125)
    for index in range(3):
        y = top + index * gap
        left = pad + (int(size * 0.055) if index == 1 else 0)
        right = size - pad - (int(size * 0.12) if index == 2 else 0)
        color = (255, 255, 255, 235) if index != 1 else (18, 24, 38, 255)
        draw.rounded_rectangle([left, y, right, y + line_h], radius=line_h // 2, fill=color)

    # 右下角小勾，表示“已核验”
    cx, cy, r = int(size * 0.745), int(size * 0.755), int(size * 0.13)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(34, 197, 94, 255))
    draw.line(
        [(cx - r * 0.42, cy + r * 0.02), (cx - r * 0.08, cy + r * 0.38), (cx + r * 0.45, cy - r * 0.32)],
        fill=(255, 255, 255, 255),
        width=max(6, int(size * 0.028)),
        joint="curve",
    )
    return image


def main() -> int:
    os.makedirs(ASSETS, exist_ok=True)
    icon = draw_icon()
    png = os.path.join(ASSETS, "icon.png")
    icon.save(png)
    print("已写出", png)

    ico = os.path.join(ASSETS, "icon.ico")
    icon.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("已写出", ico)

    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = os.path.join(tmp, "icon.iconset")
            os.makedirs(iconset)
            for base in (16, 32, 128, 256, 512):
                icon.resize((base, base), Image.LANCZOS).save(
                    os.path.join(iconset, f"icon_{base}x{base}.png")
                )
                icon.resize((base * 2, base * 2), Image.LANCZOS).save(
                    os.path.join(iconset, f"icon_{base}x{base}@2x.png")
                )
            icns = os.path.join(ASSETS, "icon.icns")
            subprocess.run(["iconutil", "-c", "icns", iconset, "-o", icns], check=True)
            print("已写出", icns)
    else:
        print("跳过 icns：当前平台没有 iconutil")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
