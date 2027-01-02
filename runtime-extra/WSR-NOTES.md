# Wii Sports Resort — runtime notes

What this repo changes in the pinned `wii-recomp` runtime, why, and against which commit. The next
chat must not have to rediscover it.

Pinned runtime: `Zontex/wii-recomp` main `b4ffa87a4efb188340b9a4d87008ef670b576adc` (the commit the
Mario Sports Mix port runs). Bump only on evidence, and write the reason here.

## Carried patches (`scripts/patch-runtime.py`)

| Patch | Why |
| --- | --- |
| `-D_FILE_OFFSET_BITS=64` in `recomp/translate/build_file.py` (Windows) | mingw-w64 `stat()` returns EOVERFLOW on a `.wrd` over 2 GB without it; the game never starts. |
| `pads.c`: pass a pad's pointer only when the pad moved it | A resting pad sits at (0, 0) and erased the mouse pointer on every poll. |
| `gx_texture.c`: call `hd_texture_apply()` after a decode | The HD texture loader (`runtime-extra/hd_textures.c`, Dolphin `tex1_…` names). |
| `input.c`: `wsr_swing_apply()` at the end of `input_snapshot()` | **Button swings.** The game reads every hit from the MotionPlus gyro and the remote's accelerometer; a keyboard or a motion-less pad has neither. `runtime-extra/wsr_swing.c` arms a gesture on a button's rising edge: a sin-shaped gyro burst (`GYRO_PEAK` 900°/s over 200 ms) on the axis the sport reads, with the matching accel pulse (1.8 g), a `1` shake and a `2` + direction lean (28°). `WII_RECOMP_SWING=0` turns it off. |
| `extract_disc.py`: retry without `--validate` when nodtool's hash check fails | The archive.org USA Rev 1 copy (item `wii-sports-resort-usa-en-fr-es-rev-1.-7z`) is a scrubbed WBFS: the SHA-1 of the archive is right and `sys/main.dol` extracts clean, but `files/banner.tpl` fails nodtool's H0 check ("Invalid H0 hash! (block 0)"). The patch extracts it again without the check and prints a warning. If a later load fails, the disc is the suspect — the EUR item `wii-sports-resort-eur-en-fr-de-es-it` holds a raw PAL WBFS. |
| `vi.c`, `gx_fifo.c`, `gx_draw.c`, `window.c`: `WII_RECOMP_FPS_LIMIT` (60 / 30 / 0 = unlimited) | Ported from the Mario Sports Mix port on the same pinned runtime: `vi.c` holds the screen's fields to that rate, and at `0` gives one field per picture the game finishes (counted in `gx_fifo.c`) so the frame loop runs as fast as the PC draws. The window title shows fps and frame time while the setting is on. The smoke's second run asserts `vi: frame rate unlocked`. |
| `gx_vulkan_pipeline.c`: full anisotropy on every filtered texture (`WII_RECOMP_ANISO=off` restores the game's own) | The Wii's chip tops out at 4×; a PC does 16×. Every linearly filtered texture (not nearest, not depth) gets the device's maximum. |
| `gx_vulkan_pipeline.c`: `WII_RECOMP_MIP_BIAS` | `VkSamplerCreateInfo.mipLodBias` from the environment, clamped to ±3 (negative is sharper). Left at 0 on the Mac, where Metal has no sampler bias. |
| `gx_vulkan.c`, `gx_vulkan_pipeline.c`, `gx_vulkan.h`: `WII_RECOMP_FILTER=off\|fxaa\|sharp\|fxaa+sharp` | A full-screen pass after the frame is drawn, before the window blit: FXAA (blends along the edge where luma jumps), an unsharp mask (`WII_RECOMP_FILTER_AMOUNT`, 0.6), or both, into an image of its own per frame in flight. The launcher's Picture filter row sets it; the smoke's filtered run photographs it and fails on a Vulkan stop. |

**Not carried: the REACH_X patch.** 177 was Mario Sports Mix's number — its menus move the cursor
1.415 times pointer x. Wii Sports Resort's fingertip map, measured from the drawn hand on the
menus (`fingertip = (304, 286) + (345, 358) · pointer` in the 608×456 shot), spans 690×716 px for
pointer ±1: a pointer value already reaches past the screen edge before ±1, so the game's own
1:1 reach is kept and no scaling patch is needed. The smoke's click points come from that map.

## MotionPlus (Wii Sports Resort is its first game)

`runtime/wii_motionplus.c` (upstream PR #15, merged 2026-11-06) is in the pinned commit: it answers at
`0xa6` until activated then `0xa4`, passes a Nunchuk / Classic controller through, copies the
attachment's identity and calibration, sends CRC-32 calibration blocks, answers the check games run
(`x`, then `y0`/`y1`) and reads 14-bit gyro per axis with fine and coarse steps.
Knobs: `motionplus = yes` in `controllers.ini` (this repo's preset sets it for all four players), `F3`,
control-pipe `motionplus on|off`, and control-pipe `gyro x y z`.
Upstream's own note on the PR: *"Not run yet. A game that uses MotionPlus … such as Wii Sports Resort."*

Anything fixed here goes in this file: what the runtime did, what the game asked for, what changed.

## Button swings — the scheme, and what is still to measure

The argument for buttons over motion is in `WSR-CONTROLS.md`, with the table for every sport
and every event on the disc. The runtime side is `wsr_swing.c`:

- **profiles** (`PROFILES[]`): `default`, `tennis`, `bowl`, `golf`, `sword`, `spin` — each one
  sets the swing's length and speed, its yaw and pitch shares, the furthest a lean goes and how
  long the lean takes to get there. Chosen by `WII_RECOMP_SWING_PROFILE` or by `profile = <name>`
  in `wsr-swing.ini` (the working directory; the launcher writes it), `default` when neither says;
- **power**: holding `BUTTON_CLASSIC_L` (keyboard `X`, the pad's left bumper) scales a swing to
  45 % — the soft swing for bowling's lane and gentle throws; the lean ramps to its full angle
  over the profile's `lean_ms`, so holding it longer leans further;
- **gestures**: `BUTTON_A`/`BUTTON_RIGHT` the right-hand swing, `BUTTON_B`/`BUTTON_LEFT` the
  left-hand one, `BUTTON_UP` forward, `BUTTON_DOWN` back, `BUTTON_ONE` a shake (held: steady),
  `BUTTON_CLASSIC_ZL`/`ZR` (or `BUTTON_TWO` + a direction) a lean;
- `WII_RECOMP_SWING=0` turns the whole thing off for A/B comparison.

A real swing turns the remote sideways *and* forward, so the gesture is a diagonal mix rather
than one axis: table tennis reads the yaw, golf and bowling the pitch arc, swordplay the whole
arc, and one mix feeds them all.

The game's own axes for its remote (`motionplus_gyro_bytes`): `gyro[0]` pitch (the remote
tipped forward/back), `gyro[1]` roll (twisted), `gyro[2]` yaw (turned left/right). If a sport
turns out to read another axis or the other sign, that is a one-line change in the mix table
and a note here saying which sport and which shot said so.

## The disc, and the fallback

The USA Rev 1 copy is a **scrubbed** WBFS: `sys/main.dol` extracts clean, `files/banner.tpl` fails
nodtool's H0 check. The `extract_disc.py` patch tells the build to carry on without the check.

If a run shows the game not getting past a screen because a file will not load, the data region of
that image is the suspect. The fallback is the **PAL** copy (RZTP01, 50 Hz), a raw WBFS in item
`wii-sports-resort-eur-en-fr-de-es-it`:

```
"id": "RZTP01", "region": "PAL (50 Hz)", "revision": 0,
"disc": {
  "source": "https://archive.org/download/wii-sports-resort-eur-en-fr-de-es-it/Wii%20Sports%20Resort%20%28EUR%29%20%28En%2CFr%2CDe%2CEs%2CIt%29.wbfs",
  "page": "https://archive.org/details/wii-sports-resort-eur-en-fr-de-es-it",
  "size": 880803840,
  "sha1": "cc05eae404cdca4ece8a3e6c708dcecbab7d9bb4"
}
```

Remember: a PAL disc runs at 50 Hz, and the launcher/pictures mention the USA disc — say so in the
README if the fallback sticks.

Second fallback, **USA and lossless (RVZ)**, the two-game disc (`SP2E01`): it boots a menu that asks
for Wii Sports or Wii Sports Resort, so a run has to pick the second one on the pointer.

```
"id": "SP2E01", "region": "USA (NTSC-U, 60 Hz)", "revision": 0,
"disc": {
  "source": "https://archive.org/download/SP2E01/Wii%20Sports%20%2B%20Wii%20Sports%20Resort%20%28USA%29%20%28En%2CFr%2CEs%29.rvz",
  "page": "https://archive.org/details/SP2E01",
  "size": 1133112684,
  "sha1": "d5dc9f9956c5fbcc8d87687289e0c92f0e4cc751"
}
```

## The control pipe, as the pinned commit has it (`recomp/README.md`)

`WII_RECOMP_CONTROL=<fifo>`, one command per line. Used by `scripts/smoke-linux.sh`.

- Remote: `press a`, `hold a`, `release a`, `pointer x y`, `stick x y`, `accel x y z` (g, the remote's own
  axes, x to its right; flat and still is `0 0 1`), `roll <degrees>`, `shake`, `nunchuk stick x y`,
  `nunchuk accel x y z`, `attach none|nunchuk|classic`, `motionplus on|off`, `gyro x y z` (degrees a second
  about the remote's own axes — the MotionPlus reading).
- `p2 press a` etc. address another player; `p2 connect` / `p2 disconnect` switch a remote on and off.
- Console: `reset`, `shot <file>` (Vulkan only), `record`, `dump`, `skip`.
- Virtual controllers, through SDL as real ones: `pad add pro`, `pad add joycons`, `pad remove <n>`,
  `pad press|hold|release <n> <button>`, `pad stick <n> left|right x y`, `pad accel <n> x y z`,
  `pad gyro <n> x y z` (degrees a second, SDL axes), `pad turn <n> <right> <up>`.
- On a new Wii the runtime makes the Wii Menu's files empty, the Mii database among them — expect the
  game to find no Miis and either offer the default one or ask for one.
- `recomp/tools/autoplay/autoplay.py look|explore|setup` is upstream's own picture-driven driver
  (needs macOS text recognition for `explore`; `look` only photographs).

## The play test's route (`scripts/smoke-linux.sh` v34)

- The opening film runs about four minutes on Lavapipe (the game drops to ~0.4× speed) and
  ignores input while it plays. After it, the game shows the "Wii Sports Resort" logo card
  (it reads `Sports2.dat` and `banner.bin` there) and then the title screen, which only
  takes **A and B together** ("Press A and B together"). The title is held (A+B) until the
  screen changes (`wait_change`, 12 s), not tapped.
- So the smoke photographs the game every few seconds and runs `scripts/screen-state.py` on
  two shots 4 s apart: `moving` = the film, `title` = a still screen that matches a 12×9 grey
  thumbnail of the title screen (`TITLE_TOLERANCE` 12; the logo card and notices stay 40+
  away), `still` = anything else stopped. It taps A through the boot notices (one tap on
  every other still pass, capped at 12 — held buttons are queued by the game during loads),
  then on `title` holds A and B together until the screen changes, photographs, and goes on.
- **The pointer map**, measured from the drawn hand: the fingertip is
  `(304, 286) + (345, 358) · pointer` in the 608×456 shot (the earlier 190 y-scale was about
  half the real one). The hand snaps to whatever item it hovers. A pointer change shows only
  after the screen/pointer change registers, so the script waits 2 s after each `pointer`
  before holding A. Every click holds A down until the 12×9 thumbnail comparison
  (`screen-state.py --compare`, `CHANGE_TOLERANCE` 14: hover highlights move 8–11, real
  screen changes 19+) says the screen has changed, and a shot (`snap`) waits up to 35 s for
  the runtime to write it (frames have taken 20 s on Lavapipe).
- Route after the title: sport select → **Table Tennis** (`pointer -0.13 -0.30`) → Match
  (same tile) → how-to card OK → Select Players → 1 player (`pointer -0.52 -0.20`) →
  "no Mii characters" note → Select a Mii → first Mii face (`pointer -0.22 -0.20`) →
  "your data will not be saved" → Continue (`pointer 0.23 0.25`) → "Guest A" OK!
  (`pointer 0.31 0.11`) → Playing Style (`pointer 0.31 -0.14` Right-handed or `-0.30 -0.14`
  Left-handed) → the match.
- A virtual Pro Controller is added through SDL at the start (`pad add pro`); every odd play
  round and every third serve swing is held on its buttons (`pad hold 1 a|b|dpad_up|dpad_down`),
  so the pad path that reaches the same button swings a real controller does is exercised.
  `gameplay.txt` reports `pad_seen` / `pad_player` from the run log.
- The short unlocked run (`WII_RECOMP_FPS_LIMIT=0`) also turns on
  `WII_RECOMP_FILTER=fxaa+sharp` and photographs one picture through its own control pipe
  (`shot-filter.ppm`); a `stop: vulkan` in either log or a missing picture fails the smoke.
  Run 57 proved the filter: `picture filter fxaa+sharp, sharpen 0.60`, ~57 fps on lavapipe,
  `shot-filter.png` written. (The v34 first attempt crashed before the v35 fail-safe build
  path — a build failure now logs `picture filter shader/pipeline failed` and leaves the
  picture unfiltered instead of stopping the game.)
- Every play shot is checked against the Table Tennis court's 12×9 thumbnail
  (`screen-state.py --court`): `gameplay.txt` records `court_seen=1`, `thumbs.txt` keeps
  every shot's thumbnail, `status.txt` says `ok` or the FAIL line, and `SMOKE_REQUIRE_COURT=1`
  fails the smoke when the court was never seen. The court's own thumbnail is still zeros in
  `COURT_THUMB` — the route has not reached the court yet.
- **The wall: the Mii warning dialog.** Runs 54–57 click the first Mii on "Select a Mii" and
  the warning ("If you select this Mii, your data will not be saved", Back / Continue) comes
  up, and then nothing moves it: Continue at `0.23 0.25` (383, 375 in the shot), `0.23 0.20`
  and `0.23 0.30` (the old map's 0.22 0.60 -> (383, 358) was tried too), Guest OK at
  `0.31 0.11`, and 200 s of A/B/up/down and pad button holds all left the dialog up
  (`wait_change` confirmed "same" with fresh shots; the snaps are ~50 ms frames, so the
  dialog really was static). v36 photographs the screen at the pointer before A is held
  (`at-NN.png`) and logs every wait's last compare distance (`wait_change: screen unchanged
  after 45s (last: same dist=...)`) so the hand's real position and any hover highlight show
  in the next run. Until that is solved the court and the full Bowling route stay out of CI.
- A second step (`SMOKE_SPORT=bowling SMOKE_TAG=bowl-`) probes Bowling: the tile click
  (`pointer 0.45 -0.30`, row 2 col 4) is proven (run 57) and opens the Bowling menu —
  **Standard Game** in the first row with two locked rows below; the probe then clicks
  Standard Game (`pointer -0.30 -0.37`, inside its (115..497, 120..185) button) and
  photographs what comes next.
- `route.txt` records every command and what the screen looked like; `screens.txt` classifies
  every saved shot. Both go to the `playtest` release with the PNGs and `gameplay.txt`.
