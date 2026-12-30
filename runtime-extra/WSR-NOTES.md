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

**Not carried: the REACH_X patch.** 177 was Mario Sports Mix's number — its menus move the cursor
1.415 times pointer x. Wii Sports Resort's cursor reach is unmeasured; measure it in GATE 3's
pointer-only smoke and put the number here with the evidence.

## MotionPlus (Wii Sports Resort is its first game)

`runtime/wii_motionplus.c` (upstream PR #15, merged 2026-11-06) is in the pinned commit: it answers at
`0xa6` until activated then `0xa4`, passes a Nunchuk / Classic controller through, copies the
attachment's identity and calibration, sends CRC-32 calibration blocks, answers the check games run
(`x`, then `y0`/`y1`) and reads 14-bit gyro per axis with fine and coarse steps.
Knobs: `motionplus = yes` in `controllers.ini` (this repo's preset sets it for all four players), `F3`,
control-pipe `motionplus on|off`, and control-pipe `gyro x y z`.
Upstream's own note on the PR: *"Not run yet. A game that uses MotionPlus … such as Wii Sports Resort."*

Anything fixed here goes in this file: what the runtime did, what the game asked for, what changed.
