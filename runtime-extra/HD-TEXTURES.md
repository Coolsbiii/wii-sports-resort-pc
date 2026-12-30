# HD texture packs

Mario Sports Mix's PC port can replace the game's textures with HD images at draw time.

## Install the RMKE01 HD texture pack (1vierock)

1. Download `RMKE01.rar` from the Internet Archive item **rmke-01**:
   https://archive.org/download/rmke-01/RMKE01.rar (about 228 MB).
2. Extract it with 7-Zip or WinRAR (the archive holds a `RMKE01` folder of Dolphin-named
   `.dds` textures: `tex1_<width>x<height>_<hash>_<format>.dds`).
3. Copy that folder into `play\mods\textures\` — keep whatever folders the archive has
   (for example `play\mods\textures\RMKE01\...`); the loader reads every folder under
   `mods\textures`.
4. Start the game with `Launch.bat` and pick a picture size of 3x or 4x. A replacement is
   drawn at its own resolution, so the HD textures stay sharp at any picture scale.

Textures with no matching file keep the game's own picture. To see what was replaced, set
the environment variable `WII_RECOMP_TEXTURE_LOG=1` before starting (or add
`set WII_RECOMP_TEXTURE_LOG=1` at the top of `Play (debug).bat`): the log then prints one
`textures: replaced <w>x<h> with <file>` line per replaced texture, and one
`textures: game tex1_<w>x<h>_<hash>_<format>` line for each texture the game draws, which is
the name to give an HD file made for that texture.

To keep a pack somewhere else, point `WII_RECOMP_HD_TEXTURES` at its folder instead of
using `play\mods\textures`.

## How a replacement is named

The loader reads the Dolphin texture pack naming, in any folder under `mods\textures`:

    tex1_<width>x<height>[_m]_<hash>[_<palette hash>][_<format>].dds
    tex1_<width>x<height>[_m]_<hash>[_<palette hash>][_<format>].png

`<width>` and `<height>` are the game's texture size in texels, `<hash>` is the 64-bit
XXH64 (seed 0) of the texture's stored bytes written as 16 hex digits, and `_m` marks a
texture with mipmaps. The palette hash and format number, when present, are ignored, so the
same pack works for every palette of a texture. A simpler `<width>x<height>_<hash>.png`
(or `.dds`) is accepted too.

Both `.dds` (DXT1, DXT3, DXT5 — including the DX10 header — and uncompressed 32-bit) and
`.png` are read. The image inside a file may be any size: 1x, 2x, 4x or larger; its own
size is used when drawn. A texture the pack has no file for keeps the game's own pixels.
