"""Génère le logo de TFT Coach (PNG + ICO) : hexagone doré et barres de stats montantes."""

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "tftcoach" / "resources"
BG_TOP, BG_BOTTOM = (34, 38, 52), (16, 18, 24)
GOLD, GOLD_DARK = (240, 192, 90), (196, 140, 50)


def hexagon(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 90)),
             cy + r * math.sin(math.radians(60 * i - 90))) for i in range(6)]


def draw_logo(size: int = 1024) -> Image.Image:
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    # fond : carré arrondi avec dégradé vertical
    grad = Image.new("RGBA", (s, s))
    gd = ImageDraw.Draw(grad)
    for y in range(s):
        t = y / s
        gd.line([(0, y), (s, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(BG_TOP, BG_BOTTOM)))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    cx, cy = s / 2, s / 2 + s * 0.01
    # halo doré
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(glow).polygon(hexagon(cx, cy, s * 0.36), fill=GOLD + (90,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(s * 0.05)))
    # hexagone : anneau doré
    d.polygon(hexagon(cx, cy, s * 0.36), fill=GOLD)
    d.polygon(hexagon(cx, cy, s * 0.30), fill=BG_BOTTOM)

    # trois barres montantes
    bw, gap, base = s * 0.075, s * 0.04, cy + s * 0.13
    heights = (0.11, 0.18, 0.27)
    x0 = cx - (3 * bw + 2 * gap) / 2
    for i, h in enumerate(heights):
        x = x0 + i * (bw + gap)
        color = GOLD if i == 2 else GOLD_DARK
        d.rounded_rectangle([x, base - s * h, x + bw, base], radius=int(bw * 0.25), fill=color)
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    big = draw_logo(1024)
    big.resize((256, 256), Image.LANCZOS).save(OUT / "logo.png")
    big.resize((64, 64), Image.LANCZOS).save(OUT / "logo_small.png")
    big.save(OUT / "tftcoach.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                          (128, 128), (256, 256)])
    print("logo écrit dans", OUT, file=sys.stderr)


if __name__ == "__main__":
    main()
