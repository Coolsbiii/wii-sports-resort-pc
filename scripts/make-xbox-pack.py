#!/usr/bin/env python3
"""Builds RZTE01-xbox.zip: Xbox controller glyphs in place of the game's Wii Remote prompts.

Wii Sports Resort draws its button prompts as small textures (tex1_<w>x<h>_<hash>_<fmt>).
The HD texture loader (runtime-extra/hd_textures.c) replaces any texture whose pack file
carries the same width, height and hash, and draws the replacement at the file's own size —
so a glyph drawn at GLYPH_SCALE x the game's pixels stays sharp on a 4x picture.

The names in MAPPING are the textures identified on `glyphs-sheet*.png` from the `hd-pack`
release (scripts/glyph-sheet.py) and confirmed in the play test's screenshots. Anything not
listed keeps the game's own picture, and a texture the pack has no file for does too.

usage: make-xbox-pack.py <out folder>
"""
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # CI installs it before calling
    sys.exit("Pillow is needed: python3 -m pip install pillow")

GLYPH_SCALE = 4

# texture name (tex1_<w>x<h>_<hash>) -> glyph name drawn by glyph_image()
MAPPING = {
    "tex1_42x42_d397a4a9d16d215d": "a",   # the (A) button icon in the game's dialogs
}

# Xbox face-button colours (Xbox One / Series pads: coloured letters on dark buttons, and
# the coloured circles every PC game shows in its prompts).
FACE = {
    "a": (22, 150, 62),    # green
    "b": (200, 40, 40),    # red
    "x": (20, 110, 200),   # blue
    "y": (235, 185, 20),   # yellow
}


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow before 10.1 has only the fixed small font
        return ImageFont.load_default()


def glyph_image(name, width, height, scale=GLYPH_SCALE):
    """The Xbox glyph for a name, at width*scale x height*scale, RGBA."""
    w, h = width * scale, height * scale
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    size = min(w, h)
    inset = max(1, size // 16)
    box = (inset, inset, w - inset, h - inset)
    if name in FACE:
        draw.ellipse(box, fill=(24, 26, 30, 255), outline=(235, 235, 235, 255), width=max(1, size // 14))
        draw.ellipse((inset * 2, inset * 2, w - inset * 2, h - inset * 2), fill=FACE[name] + (255,))
        letter = font(int(size * 0.62))
        text = name.upper()
        tw, th = draw.textbbox((0, 0), text, font=letter)[2:]
        draw.text(((w - tw) / 2, (h - th) / 2 - size * 0.06), text, fill=(255, 255, 255, 255), font=letter)
        return image
    if name in ("lb", "rb"):
        draw.rounded_rectangle(box, radius=size // 5, fill=(24, 26, 30, 255), outline=(235, 235, 235, 255),
                               width=max(1, size // 16))
        letter = font(int(size * 0.42))
        text = name.upper()
        tw, th = draw.textbbox((0, 0), text, font=letter)[2:]
        draw.text(((w - tw) / 2, (h - th) / 2 - size * 0.05), text, fill=(255, 255, 255, 255), font=letter)
        return image
    if name in ("lt", "rt"):
        draw.rounded_rectangle((inset, inset + size // 8, w - inset, h - inset), radius=size // 6,
                               fill=(24, 26, 30, 255), outline=(235, 235, 235, 255), width=max(1, size // 16))
        letter = font(int(size * 0.42))
        text = name.upper()
        tw, th = draw.textbbox((0, 0), text, font=letter)[2:]
        draw.text(((w - tw) / 2, (h - th) / 2), text, fill=(255, 255, 255, 255), font=letter)
        return image
    if name == "dpad":
        draw.rounded_rectangle(box, radius=size // 6, fill=(24, 26, 30, 255), outline=(235, 235, 235, 255),
                               width=max(1, size // 18))
        arm = size // 5
        mid_x, mid_y = w // 2, h // 2
        draw.rectangle((mid_x - arm // 2, inset * 3, mid_x + arm // 2, h - inset * 3), fill=(235, 235, 235, 255))
        draw.rectangle((inset * 3, mid_y - arm // 2, w - inset * 3, mid_y + arm // 2), fill=(235, 235, 235, 255))
        return image
    raise SystemExit(f"no drawing for glyph {name!r}")


def parse_name(stem):
    """(width, height) from tex1_<w>x<h>_<hash>...; None if it is not that shape."""
    parts = stem.split("_")
    if len(parts) < 3 or parts[0] != "tex1":
        return None
    if "x" not in parts[1]:
        return None
    w, h = parts[1].split("x", 1)
    if not (w.isdigit() and h.isdigit()):
        return None
    return int(w), int(h)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1])
    pack = out / "RZTE01-xbox"
    pack.mkdir(parents=True, exist_ok=True)
    for stem, glyph in MAPPING.items():
        size = parse_name(stem)
        if not size:
            sys.exit(f"bad texture name in MAPPING: {stem}")
        image = glyph_image(glyph, size[0], size[1])
        image.save(pack / (stem + ".png"))
    archive = out / "RZTE01-xbox.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for png in sorted(pack.glob("*.png")):
            z.write(png, "RZTE01-xbox/" + png.name)
    print(f"xbox pack: {len(MAPPING)} glyphs, {archive.stat().st_size // 1024} KB at {archive}")


if __name__ == "__main__":
    main()
