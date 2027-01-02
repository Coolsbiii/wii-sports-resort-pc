# Wii Sports Resort — native PC port

Wii Sports Resort (Wii, 2010) running as a native program on Windows and Linux. The game's PowerPC
code is translated to C and compiled for your PC ([wii-recomp](https://github.com/Zontex/wii-recomp)),
so there is no emulator and no interpreter at run time.

Sourced disc: **RZTE01 — USA (NTSC-U), 60 Hz, Rev 1**, built at **3× Wii resolution** (1824×1368,
scaled to the window). Every sport in the game needs a **Wii MotionPlus**, which the runtime simulates;
Power Cruising also wants a **Nunchuk** plugged into the remote.

**Status: work in progress.** CI sources the USA disc, builds Linux and Windows, and photographs the
headless play test (the shots land on the `playtest` release). What is proven is in the CI run; what is
still open is at the end of this file.

## Get a build — five steps on your PC

1. Open the **`latest`** release and download **`wii-sports-resort-pc-windows.zip`** (it is an LZMA
   zip: use **7-Zip** or WinRAR — Windows Explorer cannot open it).
2. Extract it anywhere outside Program Files. You get a `play\` folder with everything in it.
3. Double-click **`play\Launch.bat`** and press the big green **Play** button (or just press Enter).
   Picture quality and full screen are on that first window; every other setting is behind
   **More settings** and already has a good default. `play\Play.bat` skips the window and starts
   the game straight away.
4. In the game: the opening skydive plays once. On the title screen press **A and B together**
   (`E` and `Backspace`), then point the mouse at a sport on the island and click **A** (left mouse
   button). Inside a sport, **`E`/`Enter` swings right (forehand), `Backspace` swings left
   (backhand), `W` swings forward, `S` swings back**; hold **`X`** while swinging for a soft one.
   There is no motion to wave — every swing is a button (`runtime-extra/WSR-CONTROLS.md` has every
   sport, every event).
5. Saves: **More settings** → **Save for this run** backs up and restores; the game's own save lives
   in `play\saves`.

## What's in here

| Path | What it is |
| --- | --- |
| `game.json` | Port config: game id, scale, pinned runtime commit, the sourced disc (URL + size + SHA-1) |
| `scripts/setup-linux.sh` | Builds `play/` from a disc on Linux (downloads + checks the disc if asked) |
| `scripts/setup-windows.ps1` | Same on Windows |
| `scripts/patch-runtime.py` | Runtime patches carried by this repo — see `runtime-extra/WSR-NOTES.md` |
| `scripts/smoke-linux.sh` | CI play test: boots the built game under Xvfb + lavapipe, drives it on the control pipe, watches the screen with `scripts/screen-state.py` until the title is up, saves PNGs + `fps.txt` (`docs/PLAYTEST.md`) |
| `scripts/controllers.ini` | The shipped keyboard + mouse preset — MotionPlus on for all four players |
| `scripts/screen-state.py` | Reads a shot (PPM or PNG) and says whether it is the title screen — the play test waits for the title with it instead of timing the opening film |
| `scripts/launcher/` | Launcher: a home screen with one big Play button, picture quality and full screen; sound, MotionPlus, remotes, swing profile, frame rate and saves under More settings |
| `runtime-extra/` | HD texture loader (`hd_textures.c`), `HD-TEXTURES.md`, `WSR-CONTROLS.md`, `WSR-NOTES.md` |
| `scripts/saves.py`, `saves-cli.ps1`, `Saves.ps1` | Save tool: list, timestamped backups, restore, start from a backup or a fresh Wii save |
| `scripts/release-linux.sh`, `release-windows.ps1` | CI: publish the builds to the rolling `latest` release |
| `.github/workflows/` | `build.yml` (build + play test + release), `saves.yml` (save tool, HD loader, launcher syntax), `ollie-watch.yml` (the 15-minute caretaker) |

The `latest` release also carries the ready-built Linux `tar.zst`. CI builds and play-tests every
push; the screenshots of the last run are on the **`playtest`** release, and the 2× upscaled texture
pack on **`hd-pack`**.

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

## Speed and picture

- **60 fps** is the game's own rate (the USA disc runs at 60 Hz NTSC). The **Frame rate** setting in
  the launcher's More settings sets the runtime's `WII_RECOMP_FPS_LIMIT`: `60`, `30`, or **`0`
  (unlimited)** — the game loop then runs as fast as the PC draws, with audio and input left on real
  time, and the window title shows the fps and frame time as the number climbs.
- **Resolution**: the build is made at 3× the Wii's own; the launcher starts at **4×** (2560×1920
  internal, scaled to the window in sharp Vulkan) and offers 1×, 2×, 2.5×, 3× and 4× — menus and HUD
  scale with it. Override per run: `WII_RECOMP_SCALE=4/1 play/launch.sh`.
- **Full screen**: `F11` or `Alt+Enter` (or the launcher's full-screen row).
- **Picture filter**: the launcher's **More settings → Picture filter** sets the runtime's
  `WII_RECOMP_FILTER`: `fxaa` smooths jagged edges, `sharp` sharpens (unsharp mask, strength
  `WII_RECOMP_FILTER_AMOUNT`, 0.6 by default), `fxaa+sharp` does both, `off` is the game as drawn.
  `WII_RECOMP_MIP_BIAS` (e.g. `-0.5`) biases texture mip levels (negative sharper) on Windows and Linux.
- **HD textures**: drop a Dolphin-named pack in `play\mods\textures` (`runtime-extra/HD-TEXTURES.md`).
  The `hd-pack` release also carries `RZTE01-xbox.zip`, the game's (A) button icon redrawn
  as an Xbox A (the other prompts keep the game's look until their textures are identified).

## Launcher

`play\Launch.bat` (Windows) or `play/launch.sh` (Linux): one green **Play** button, a **Picture
quality** list and a **Start in full screen** box — that is the whole first screen, and its defaults
are already the good ones. **Controls...** shows what every key and button does; **More settings...**
has the rest: sound, **MotionPlus** (on by default — every sport needs it), each remote's attachment
(none / Nunchuk / Classic), the swing profile, the frame rate, and Save data (back up now, start from
a backup, start from a fresh Wii save). Choices are saved in `play/launcher.ini`; delete it for
defaults. `play\Play.bat` starts the game with no window at all.

## Keyboard controls — buttons only, no motion

The shipped `scripts/controllers.ini` puts the remote on keyboard and mouse, and the runtime
(`runtime-extra/wsr_swing.c`) turns each swing press into the gyro burst and accelerometer
kick a real swing makes. Nothing is waved: `A` forehand, `B` backhand, the D-pad for
topspin/slice, `1` to shake, `2` + a direction to lean. `runtime-extra/WSR-CONTROLS.md` has
the per-sport table.

| Key / button | Wii Remote |
| --- | --- |
| `A` (`E`, `Enter`, left click) | A — confirm, **the right-hand swing** (diagonal up-right) |
| `B` (`Backspace`, right click) | B — back, **the left-hand swing** (diagonal up-left) |
| `↑` / `W` (D-pad up) | **Forward swing** — bowl, throw, shoot, golf downswing |
| `↓` / `S` (D-pad down) | **Back swing** — slice, chop, backswing |
| `←` `→` / `A` `D` (D-pad) | The same left / right swings |
| `1` (tap or hold) | Shake the remote; held, a steady shake (pedalling, paddling) |
| `F` / `V` | Lean the remote left / right (edge, bow draw, twist, bank) |
| `2` held + a direction | The same lean, on the chord |
| `Q` | The runtime's shake key |
| Mouse | Pointer: menus, the sport map, aim |
| `=` / `-`, `H`, `Space` | + / −, Home, Balance Board |
| `C`, `Z` | Nunchuk C / Z (Power Cruising) |
| `F2` / `F3` | Next attachment / MotionPlus |
| `F11` or `Alt+Enter` | Full screen |

Any controller SDL3 knows (Xbox, PlayStation, Switch Pro, Switch 2) plays the same way:
right face button = forehand, bottom face / ZR = backhand, D-pad the same swings, left face
= shake. `WII_RECOMP_SWING=0` turns the button swings off. Everything is rebindable in
`play/controllers.ini`.

## HD textures

`play/mods/textures` takes Dolphin-named texture packs (`tex1_<W>x<H>_<xxh64>...png|dds`); a texture
with no file keeps the game's own. `runtime-extra/HD-TEXTURES.md` has the details and how to see the
names this build draws. CI also builds **`RZTE01-hd.zip`** on the **`hd-pack`** release: the
textures the play test decodes (400+ so far) upscaled 2× with Lanczos and a light unsharp
mask — unzip it into `play\mods\textures` (so that
`play\mods\textures\RZTE01\` holds the PNGs). The same release carries a numbered contact sheet
(`RZTE01-sheet.png` + `.txt`) of the small textures.

## Legal

No game code or data lives in this repository — only config and scripts. The CI-built artifacts and
release contain the game's data because the build is made from the disc.

Licensed GPL-3.0 (see `LICENSE`). Credits in `CREDITS.md`. Not affiliated with or endorsed by Nintendo.

## Still open

- the play test drives Table Tennis from boot through its menus to the Mii warning dialog;
  that dialog ("your data will not be saved") has stayed up through every A click and button
  press so far (runs 54–57), and the Table Tennis court itself is not reached in CI yet. The
  smoke now photographs the screen at the pointer before each click (`at-NN.png`) and logs
  compare distances to pin down why (`docs/PLAYTEST.md`);
- the Bowling probe reaches the Bowling menu (tile `0.45 -0.30`) and clicks Standard Game;
  the full Bowling route into its lane is next;
- which way each sport reads the swing's sign — a flipped forehand is one line in the mix table;
- per-sport profiles are tuning you pick, not something the port knows from the sport on screen;
- the Xbox glyph pack swaps only the (A) icon so far (other prompt textures not yet identified).
