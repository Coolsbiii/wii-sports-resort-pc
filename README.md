# Wii Sports Resort — native PC port

Wii Sports Resort (Wii, 2009) running as a native program on Windows and Linux. The game's PowerPC
code is translated to C and compiled for your PC ([wii-recomp](https://github.com/Zontex/wii-recomp)),
so there is no emulator and no interpreter at run time.

Sourced disc: **RZTE01 — USA (NTSC-U), 60 Hz, Rev 1**, built at **2× Wii resolution** (1280×960,
scaled to the window). Every sport needs a Wii MotionPlus, which the runtime simulates; Power Cruising
also wants a Nunchuk plugged into the remote.

**Status: work in progress.** The first gate is the build and the boot play test: CI sources the USA disc,
builds Linux and Windows, and photographs the boot on a headless run (the screenshots land on the
`playtest` release). What is proven so far is written in the CI run; what is still open is listed at the
end of it.

## What's in here

| Path | What it is |
| --- | --- |
| `game.json` | Port config: game id, scale, pinned runtime commit, the sourced disc (URL + size + SHA-1) |
| `scripts/setup-linux.sh` | Builds `play/` from a disc on Linux (downloads + checks the disc if asked) |
| `scripts/setup-windows.ps1` | Same on Windows |
| `scripts/smoke-linux.sh` | CI play test: boots the built game under Xvfb + lavapipe and drives it on the control pipe; PNGs + `fps.txt` |
| `scripts/patch-runtime.py` | Runtime patches carried by this repo (see `runtime-extra/WSR-NOTES.md`) |
| `scripts/controllers.ini` | The shipped keyboard + mouse preset, MotionPlus on for all four players |
| `scripts/launcher/` | Launcher: settings screen + Save data rows, copied into `play/` by the setup scripts |
| `runtime-extra/` | HD texture loader (`hd_textures.c`), `WSR-NOTES.md`, `HD-TEXTURES.md` |
| `scripts/saves.py`, `saves-cli.ps1`, `Saves.ps1`, `test-saves.sh` | Save tool: list, timestamped backups, restore, start from a backup or a fresh Wii save |
| `scripts/release-linux.sh`, `release-windows.ps1` | CI: publish the builds to the rolling `latest` release |
| `.github/workflows/build.yml` | CI: sources the disc, builds Linux + Windows, play-tests, publishes |
| `.github/workflows/ollie-watch.yml`, `scripts/ollie-watch.py` | 15-minute caretaker for the night shift |

## Get a build

The `latest` release carries the ready-built zips made from the USA disc in CI. On Windows: extract
with **7-Zip** (the zip is LZMA; Explorer cannot read it), then run `play\Launch.bat`.

**Build it yourself from your own disc:**

```sh
# Linux
bash scripts/setup-linux.sh /path/to/your/game.iso   # .iso, .rvz, .wbfs
play/play.sh
```

```powershell
# Windows (needs MSYS2, Python 3, Git)
.\scripts\setup-windows.ps1 -Disc "D:\path\to\your\game.rvz"
play\Launch.bat
```

Leave the disc path off / pass `-Fetch` to download the USA disc named in `game.json` (SHA-1 checked).

## Keyboard controls

The shipped `scripts/controllers.ini` puts the remote on keyboard and mouse: mouse = pointer, left click
or `E`/`Enter` = A, right click or `Backspace` = B, `WASD`/arrows = D-pad and sticks, `Q` = shake (a
swing), `1`/`2`, `=`/`-`, `H` = Home, `C`/`Z` = Nunchuk, `F2` = next attachment, `F3` = MotionPlus,
`Space` = Balance Board. Everything is rebindable in `play/controllers.ini`.

## Legal

No game code or data lives in this repository — only config and scripts. The CI-built artifacts and
release contain the game's data because the build is made from the disc.

Licensed GPL-3.0 (see `LICENSE`). Credits in `CREDITS.md`. Not affiliated with or endorsed by Nintendo.
