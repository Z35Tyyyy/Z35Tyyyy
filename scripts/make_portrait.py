"""Turn the GitHub avatar into the colored ASCII portrait used by the profile card.

Run it again only when the avatar changes:

    uv run --with pillow scripts/make_portrait.py

It writes scripts/portrait.json. The daily card build (profile.py) reads that file and
needs nothing outside the Python standard library.
"""
import io
import json
import urllib.request
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

AVATAR = "https://avatars.githubusercontent.com/u/160515844?v=4&s=460"
COLS, ROWS = 50, 25          # one character cell is about twice as tall as it is wide
DARK_RAMP = " .,:;i1tfLCG08@"  # dim to bright: bright paint becomes dense characters on the dark card
LIGHT_RAMP = " .,:;i1tfLCG08@"  # light to dark: dark paint becomes dense ink on the light card
COLORS = 20                  # quantize to a small palette so the SVG stays small

OUT = Path(__file__).with_name("portrait.json")


def hexcolor(rgb):
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb[:3])


def luminance(rgb):
    r, g, b = (c / 255 for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def mix(rgb, target, amount):
    return tuple(c + (t - c) * amount for c, t in zip(rgb[:3], target))


def runs(chars, colors):
    """Merge neighbouring characters that share a color into [text, color] runs."""
    out = []
    for ch, color in zip(chars, colors):
        if ch == " ":
            color = None
        if out and out[-1][1] == color:
            out[-1][0] += ch
        else:
            out.append([ch, color])
    return out


def main():
    raw = urllib.request.urlopen(AVATAR, timeout=30).read()
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    small = img.resize((COLS, ROWS), Image.LANCZOS)
    tone = ImageOps.autocontrast(ImageOps.grayscale(small), cutoff=2)
    paint = ImageEnhance.Color(small).enhance(1.25).quantize(colors=COLORS, method=Image.MEDIANCUT).convert("RGB")

    dark_rows, light_rows = [], []
    for y in range(ROWS):
        d_chars, d_cols, l_chars, l_cols = [], [], [], []
        for x in range(COLS):
            t = tone.getpixel((x, y)) / 255
            dark_t = t ** 1.9          # quiet the mid-blue wall; the lamps and their glow stay dense
            light_t = (1 - t) ** 2.1   # on paper, shadows and lamp shades carry the ink
            rgb = paint.getpixel((x, y))
            # Dark card: brighter paint -> denser glyph, colour lifted so deep blues stay visible.
            d_chars.append(DARK_RAMP[min(int(dark_t * len(DARK_RAMP)), len(DARK_RAMP) - 1)])
            lift = 0.0 if luminance(rgb) > 0.35 else 0.35
            d_cols.append(hexcolor(mix(rgb, (200, 214, 255), lift)))
            # Light card: darker paint -> denser ink, colour darkened until it reads on paper.
            l_chars.append(LIGHT_RAMP[min(int(light_t * len(LIGHT_RAMP)), len(LIGHT_RAMP) - 1)])
            ink = rgb
            while luminance(ink) > 0.42:
                ink = mix(ink, (20, 26, 60), 0.18)
            l_cols.append(hexcolor(ink))
        dark_rows.append(runs(d_chars, d_cols))
        light_rows.append(runs(l_chars, l_cols))

    OUT.write_text(json.dumps({"cols": COLS, "rows": ROWS, "dark": dark_rows, "light": light_rows}, separators=(",", ":")))
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
    for row in dark_rows:
        print("".join(text for text, _ in row))


if __name__ == "__main__":
    main()
