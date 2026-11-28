"""生成 ARacing 图标（构建用）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 256
OUT = Path(__file__).with_name("aracing.ico")


def main() -> None:
    image = Image.new("RGBA", (SIZE, SIZE), (14, 18, 24, 255))
    draw = ImageDraw.Draw(image)
    margin = 16
    radius = 44
    draw.rounded_rectangle(
        (margin, margin, SIZE - margin, SIZE - margin),
        radius=radius,
        outline=(0, 210, 255, 255),
        width=8,
    )
    for index, offset in enumerate((0, 18, 36)):
        alpha = 210 - index * 45
        draw.line(
            (54, 176 + offset // 3, 202, 132 + offset // 3),
            fill=(0, 210, 255, alpha),
            width=10 - index * 2,
        )
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 132)
    except OSError:
        font = ImageFont.load_default()
    text = "A"
    box = draw.textbbox((0, 0), text, font=font)
    tw = box[2] - box[0]
    th = box[3] - box[1]
    draw.text(
        ((SIZE - tw) / 2 - box[0], (SIZE - th) / 2 - box[1] - 12),
        text,
        font=font,
        fill=(245, 249, 255, 255),
    )
    image.save(OUT, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(OUT)


if __name__ == "__main__":
    main()
