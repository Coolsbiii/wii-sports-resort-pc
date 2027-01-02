#!/usr/bin/env python3
"""Builds an HD texture pack from the textures the game decoded.

The runtime writes each texture it decodes as a PPM when WII_RECOMP_TEXTURE_DUMP names a
folder (runtime-extra/hd_textures.c). This reads them, upscales each by the given factor
with Lanczos, crispens it with a light unsharp mask, and writes PNGs named the way the HD
loader reads them (tex1_<W>x<H>_<hash>.png) into <out>/RZTE01/, then zips that folder for
the release.

With --sheet it also writes RZTE01-sheet.png (a numbered grid of the small textures — the
button icons, fonts and cursor are among them) and RZTE01-sheet.txt (what each number is),
so the textures that draw the game's Wii Remote prompts can be found by eye.

With --merge <existing zip> the textures already in that pack are carried into the new one
unless this run decoded them again, so a play test that stops earlier than the last one
never shrinks the published pack.

usage: make-hd-pack.py <dump folder> <out folder> [scale] [--sheet] [--merge <old.zip>]
"""
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
except ImportError:  # the CI job installs it before calling
    sys.exit("Pillow is needed: python3 -m pip install pillow")

MAX_SIDE = 2048   # a texture bigger than this already fills a 4x picture: no upscale
MIN_SIDE = 8      # glyphs and speckles read worse upscaled; they ship at their own size
SHEET_LIMIT = 128  # biggest texture that goes on the contact sheet
SHARPEN = (1.2, 60, 2)  # unsharp mask after the upscale (radius px, amount %, threshold)


def contact_sheet(src, out):
    """A numbered grid of the small textures, and the number-to-name list beside it."""
    small = []
    for ppm in sorted(src.glob("tex1_*.ppm")):
        try:
            image = Image.open(ppm).convert("RGBA")
        except OSError:
            continue
        if max(image.size) <= SHEET_LIMIT:
            small.append((ppm.stem, image))
    if not small:
        return None
    cols, cell = 8, 128
    rows = (len(small) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), (28, 30, 36))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.load_default(size=15)
    except TypeError:  # Pillow before 10.1 has only the fixed small font
        font = ImageFont.load_default()
    for index, (name, image) in enumerate(small):
        x, y = (index % cols) * cell, (index // cols) * cell
        thumb = image.copy()
        thumb.thumbnail((cell - 16, cell - 30))
        sheet.paste(thumb, (x + (cell - thumb.width) // 2, y + 4), thumb)
        draw.text((x + 6, y + cell - 24), str(index), fill=(255, 230, 90), font=font)
    sheet.save(out / "RZTE01-sheet.png")
    (out / "RZTE01-sheet.txt").write_text("".join(f"{i}: {name}\n" for i, (name, _) in enumerate(small)))
    return len(small)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    args = sys.argv[1:]
    merge = None
    if "--merge" in args:
        at = args.index("--merge")
        if at + 1 >= len(args):
            sys.exit("--merge needs the existing zip")
        merge = Path(args[at + 1])
        del args[at:at + 2]
    src, out = Path(args[0]), Path(args[1])
    numbers = [a for a in args[2:] if not a.startswith("--")]
    scale = int(numbers[0]) if numbers else 2
    pack = out / "RZTE01"
    pack.mkdir(parents=True, exist_ok=True)
    merged = 0
    if merge and merge.exists():
        with zipfile.ZipFile(merge) as old:
            for member in old.namelist():
                if not member.endswith(".png"):
                    continue
                target = pack / Path(member).name
                if not target.exists():
                    target.write_bytes(old.read(member))
                    merged += 1
        print(f"kept {merged} texture(s) from {merge}")
    made = 0
    for ppm in sorted(src.glob("tex1_*.ppm")):
        try:
            image = Image.open(ppm).convert("RGB")
        except OSError:
            continue
        width, height = image.size
        if min(width, height) >= MIN_SIDE and max(width, height) <= MAX_SIDE:
            image = image.resize((width * scale, height * scale), Image.LANCZOS)
            image = image.filter(ImageFilter.UnsharpMask(radius=SHARPEN[0], percent=SHARPEN[1], threshold=SHARPEN[2]))
        image.save(pack / (ppm.stem + ".png"))
        made += 1
    archive = out / "RZTE01-hd.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for png in sorted(pack.glob("*.png")):
            z.write(png, "RZTE01/" + png.name)
    print(f"hd pack: {made} textures this run, {merged} kept, {archive.stat().st_size // 1048576} MB zip at {archive}")
    if "--sheet" in sys.argv:
        count = contact_sheet(src, out)
        print(f"contact sheet: {count} textures up to {SHEET_LIMIT} px at {out / 'RZTE01-sheet.png'}")
    if not made:
        sys.exit("no textures dumped")


if __name__ == "__main__":
    main()
