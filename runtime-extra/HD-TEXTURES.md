# HD texture packs

Wii Sports Resort's PC port can replace the game's textures with HD images at draw time.

A ready-made pack is built by CI: **`RZTE01-hd.zip` on the `hd-pack` release** holds every
texture the play test decoded (400+ so far) upscaled 2× with Lanczos and a light unsharp
mask, named the Dolphin way. The
same release has `RZTE01-sheet.png` and `RZTE01-sheet.txt`: a numbered contact sheet of the small
textures (the button icons and on-screen prompts among them) with the name each number stands for.
Packs made for Dolphin work here too when their files carry the same `tex1_...` names; the Dolphin
wiki's Wii Sports Resort page is where the community's pack lives.

## Install a pack

1. Unzip the pack with 7-Zip or WinRAR (whatever folders it has — the loader reads every folder under
   `mods\textures`).
2. Copy that folder into `play\mods\textures\` — for example `play\mods\textures\RZTE01\...`.
3. Start the game. A replacement is drawn at its own resolution, so HD textures stay sharp at any
   picture scale.

Textures with no matching file keep the game's own picture. Set `WII_RECOMP_TEXTURE_LOG=1` before
starting and the log prints one `textures: replaced <w>x<h> with <file>` line per replaced texture and
one `textures: game tex1_<w>x<h>_<hash>_<format>` line for each texture the game draws — that list is
the name to give an HD file made for a texture. The CI play test writes those lines to
`smoke/textures.txt`, so the names this build draws can be read without running anything yourself.

To keep a pack somewhere else, point `WII_RECOMP_HD_TEXTURES` at its folder instead of using
`play\mods\textures`.

## Xbox glyph pack

**`RZTE01-xbox.zip` on the `hd-pack` release** swaps the game's Wii Remote button prompts for
Xbox controller glyphs (A / B / X / Y, bumpers, triggers, d-pad). It is built by
`scripts/make-xbox-pack.py` from the texture names listed in its `MAPPING` table, which are
the prompt textures picked out on the `glyphs-sheet*.png` contact sheets. So far `MAPPING`
holds the game's 42×42 **(A)** button icon — the (B), 1 and 2 prompts are not separate
letter icons in the textures the play test has decoded (the 36×32 set is the curved cursor
and arrow pieces, the 44×32 set is UI panels); whatever is not in `MAPPING` keeps the game's
own picture. CI rebuilds the sheets and the Xbox pack from the merged HD zip on every run,
so they always match the pack the release carries. It is a normal pack: unzip it into
`play\mods\textures` beside the HD textures (both folders are read).

## How a replacement is named

The loader reads the Dolphin texture pack naming, in any folder under `mods\textures`:

    tex1_<width>x<height>[_m]_<hash>[_<palette hash>][_<format>].dds
    tex1_<width>x<height>[_m]_<hash>[_<palette hash>][_<format>].png

`<width>` and `<height>` are the game's texture size in texels, `<hash>` is the 64-bit XXH64 (seed 0)
of the texture's stored level-0 bytes written as 16 hex digits, and `_m` marks a texture with mipmaps.
The palette hash and format number, when present, are ignored, so the same pack works for every palette
of a texture. A simpler `<width>x<height>_<hash>.png` (or `.dds`) is accepted too.

Both `.dds` (DXT1, DXT3, DXT5 — including the DX10 header — and uncompressed 32-bit) and `.png` are
read. The image inside a file may be any size: 1x, 2x, 4x or larger; its own size is used when drawn.
A texture the pack has no file for keeps the game's own pixels.
