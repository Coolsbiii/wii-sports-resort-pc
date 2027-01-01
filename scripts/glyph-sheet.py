#!/usr/bin/env python3
"""Zoomed contact sheet of the small textures in an HD pack zip.

make-hd-pack.py --sheet draws every texture up to 128 px at 1x in 128 px cells, which is
too small to tell a Wii Remote's A button from its B, or the remote drawings from the
prompt icons. This reads the pack zip and draws the small ones (max side <= GLYPH_LIMIT)
at up to 4x, numbered, with the number-to-name list beside it, so the textures that draw
the game's Wii Remote prompts can be picked out for the Xbox glyph pack.

usage: glyph-sheet.py <RZTE01-hd.zip | folder> <out folder>
"""
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # the workflow installs it before calling
    sys.exit("Pillow is needed: python3 -m pip install pillow")

GLYPH_LIMIT = 64   # only textures this small are drawn (button icons, small prompts)
COLS, CELL = 6, 192
MAX_ZOOM = 4


def textures(source, out):
    """[(name, path-to-png)] from the zip (extracted to out) or the folder."""
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    if source.is_dir():
        for png in sorted(source.rglob("tex1_*.png")):
            entries.append((png.stem, png))
    else:
        with zipfile.ZipFile(source) as z:
            for member in sorted(z.namelist()):
                if not member.endswith(".png") or "tex1_" not in member:
                    continue
                target = out / Path(member).name
                if not target.exists():
                    target.write_bytes(z.read(member))
                entries.append((target.stem, target))
    return entries


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    small = []
    for name, path in textures(source, out / "unpacked"):
        try:
            image = Image.open(path).convert("RGBA")
        except OSError:
            continue
        if max(image.size) <= GLYPH_LIMIT:
            small.append((name, image))
    if not small:
        sys.exit("no small textures found")
    # Biggest first so like-sized icons sit together; then by name, for a stable sheet.
    small.sort(key=lambda item: (-max(item[1].size), item[0]))
    rows = (len(small) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * CELL, rows * CELL), (28, 30, 36))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=15)
    except TypeError:  # Pillow before 10.1 has only the fixed small font
        font = ImageFont.load_default()
    for index, (name, image) in enumerate(small):
        x, y = (index % COLS) * CELL, (index // COLS) * CELL
        zoom = max(1, min(MAX_ZOOM, (CELL - 56) // max(image.size)))
        big = image.resize((image.width * zoom, image.height * zoom), Image.NEAREST)
        sheet.paste(big, (x + (CELL - big.width) // 2, y + 6), big)
        size = f"{image.width}x{image.height}"
        draw.text((x + 6, y + CELL - 44), str(index), fill=(255, 230, 90), font=font)
        draw.text((x + 6, y + CELL - 26), f"{image.width}x{image.height}", fill=(150, 160, 175), font=font)
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(out / "glyphs-sheet.png")
    (out / "glyphs-sheet.txt").write_text("".join(f"{i}: {name}\n" for i, (name, _) in enumerate(small)))
    print(f"glyph sheet: {len(small)} textures up to {GLYPH_LIMIT} px at {out / 'glyphs-sheet.png'}")


if __name__ == "__main__":
    main()
