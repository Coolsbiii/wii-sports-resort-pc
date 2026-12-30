#!/usr/bin/env python3
"""Builds an HD texture pack from the textures the game decoded.

The runtime writes each texture it decodes as a PPM when WII_RECOMP_TEXTURE_DUMP names a
folder (runtime-extra/hd_textures.c). This reads them, upscales each by the given factor
with Lanczos and writes PNGs named the way the HD loader reads them
(tex1_<W>x<H>_<hash>.png) into <out>/RZTE01/, then zips that folder for the release.

usage: make-hd-pack.py <dump folder> <out folder> [scale]
"""
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # the CI job installs it before calling
    sys.exit("Pillow is needed: python3 -m pip install pillow")

MAX_SIDE = 2048   # a texture bigger than this already fills a 4x picture: no upscale
MIN_SIDE = 8      # glyphs and speckles read worse upscaled; they ship at their own size


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    scale = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    pack = out / "RZTE01"
    pack.mkdir(parents=True, exist_ok=True)
    made = 0
    for ppm in sorted(src.glob("tex1_*.ppm")):
        try:
            image = Image.open(ppm).convert("RGB")
        except OSError:
            continue
        width, height = image.size
        if min(width, height) >= MIN_SIDE and max(width, height) <= MAX_SIDE:
            image = image.resize((width * scale, height * scale), Image.LANCZOS)
        image.save(pack / (ppm.stem + ".png"))
        made += 1
    archive = out / "RZTE01-hd.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for png in sorted(pack.glob("*.png")):
            z.write(png, "RZTE01/" + png.name)
    print(f"hd pack: {made} textures, {archive.stat().st_size // 1048576} MB zip at {archive}")
    if not made:
        sys.exit("no textures dumped")


if __name__ == "__main__":
    main()
