#!/usr/bin/env python3
"""Zoomed contact sheet of the small textures in an HD pack zip.

make-hd-pack.py --sheet draws every texture up to 128 px at 1x in 128 px cells, which is
too small to tell a Wii Remote's A button from its B, or the remote drawings from the
prompt icons. This reads the pack zip and draws the small ones (the game's own size, from
the file name, <= GLYPH_LIMIT) on big cells, numbered, with the number-to-name list
beside it, so the textures that draw the game's Wii Remote prompts can be picked out for
the Xbox glyph pack.

The pack's PNGs are upscaled (2x from make-hd-pack.py), so a texture's own size — the one
the game draws at and the name carries — is what the sheet filters and labels by.

usage: glyph-sheet.py <RZTE01-hd.zip | folder> <out folder>
"""
import re
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # the workflow installs it before calling
    sys.exit("Pillow is needed: python3 -m pip install pillow")

GLYPH_LIMIT = 64   # the biggest texture, in the game's own pixels, that goes on the sheet
MID_RANGE = (33, 48)  # the second sheet: the button-prompt sizes (the 36x32 / 36x36 icons)
COLS, CELL = 6, 192
NAME_SIZE = re.compile(r"tex1_(\d+)x(\d+)_")


def textures(source, out):
    """[(name, game width, game height, png path)] from the zip (unpacked into out) or folder."""
    out.mkdir(parents=True, exist_ok=True)
    files = []
    if source.is_dir():
        files = sorted(source.rglob("tex1_*.png"))
    else:
        with zipfile.ZipFile(source) as z:
            for member in sorted(z.namelist()):
                if not member.endswith(".png") or "tex1_" not in member:
                    continue
                target = out / Path(member).name
                if not target.exists():
                    target.write_bytes(z.read(member))
                files.append(target)
    sized = []
    for png in files:
        match = NAME_SIZE.search(png.stem)
        if match:
            sized.append((png.stem, int(match.group(1)), int(match.group(2)), png))
    return sized


def draw_sheet(small, out, stem):
    rows = (len(small) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * CELL, rows * CELL), (28, 30, 36))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=15)
    except TypeError:  # Pillow before 10.1 has only the fixed small font
        font = ImageFont.load_default()
    for index, (name, game_w, game_h, image) in enumerate(small):
        x, y = (index % COLS) * CELL, (index // COLS) * CELL
        big = image.copy()
        big.thumbnail((CELL - 16, CELL - 56), Image.LANCZOS)
        sheet.paste(big, (x + (CELL - big.width) // 2, y + 6), big)
        draw.text((x + 6, y + CELL - 44), str(index), fill=(255, 230, 90), font=font)
        draw.text((x + 6, y + CELL - 26), f"{game_w}x{game_h}", fill=(150, 160, 175), font=font)
    sheet.save(out / f"{stem}.png")
    (out / f"{stem}.txt").write_text("".join(f"{i}: {name}\n" for i, (name, _, _, _) in enumerate(small)))
    print(f"glyph sheet: {len(small)} textures in {stem}.png")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    small = []
    for name, game_w, game_h, path in textures(source, out / "unpacked"):
        if max(game_w, game_h) > GLYPH_LIMIT:
            continue
        try:
            image = Image.open(path).convert("RGBA")
        except OSError:
            continue
        small.append((name, game_w, game_h, image))
    if not small:
        sys.exit("no small textures found")
    # Biggest first so like-sized icons sit together; then by name, for a stable sheet.
    small.sort(key=lambda item: (-max(item[1], item[2]), item[0]))
    out.mkdir(parents=True, exist_ok=True)
    draw_sheet(small, out, "glyphs-sheet")
    mid = [item for item in small if MID_RANGE[0] <= max(item[1], item[2]) <= MID_RANGE[1]]
    if mid:
        draw_sheet(mid, out, "glyphs-sheet-mid")


if __name__ == "__main__":
    main()
