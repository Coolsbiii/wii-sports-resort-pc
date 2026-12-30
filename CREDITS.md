# Credits

This port stands on other people's work:

- **[wii-recomp](https://github.com/Zontex/wii-recomp)** by Zontex — the Wii rebuilt as
  native software: static PowerPC-to-C recompiler + native runtime. Pinned at main
  `b4ffa87a4efb188340b9a4d87008ef670b576adc` (2026-12-14). GPL-3.0-or-later.
- **[wii-recomp `windows-port` fork](https://github.com/SirWinstonChurchillTheFirst/wii-recomp)**
  by SirWinstonChurchillTheFirst — where the Windows port and the >2 GB `.wrd` fix
  (`-D_FILE_OFFSET_BITS=64`) were first worked out; `scripts/patch-runtime.py` still adds
  that flag on older pins (a no-op on main, which has it). GPL-3.0-or-later.
- **[mario-sports-mix-native](https://github.com/SirWinstonChurchillTheFirst/mario-sports-mix-native)**
  — the reference MSM port config on the same runtime (PAL build). GPL-3.0-or-later.
- **[Dolphin](https://dolphin-emu.org/)** — hardware behaviour reference for the runtime.
- **[nod](https://github.com/encounter/nod)** — reads the disc image (`nodtool`).
- **[MSM-Deluxe-Tools](https://github.com/yoshakami/MSM-Deluxe-Tools)** by yoshakami (MIT) —
  `n.exe` (LH decompression/recompression of the game's files) and the file-format notes for
  the texture, font and message archives the prompts mod edits. MIT.
- **[WiiBrew](https://wiibrew.org)**, YAGCD, Hector Martin and others — console docs.

Mario Sports Mix is a trademark of Nintendo. This project is not affiliated with or
endorsed by Nintendo.
