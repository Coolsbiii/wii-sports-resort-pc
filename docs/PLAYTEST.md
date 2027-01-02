# Play test — what `scripts/smoke-linux.sh` does and how to read it

CI runs it on every push, on the built Linux game, with no screen and no GPU: Xvfb +
Mesa's software Vulkan (lavapipe). It drives the console the way the runtime's control pipe
takes input (`WII_RECOMP_CONTROL`), photographs each gate and writes the frame times.

## What it does

1. **Boot.** Taps A through the health notice and the wrist strap notice.
2. **The opening film.** It runs about four minutes on the software renderer (the game
   drops to about 0.4× speed), and any input is ignored while it plays. So the script
   photographs the game every few seconds (two pictures 4 s apart) and asks
   `scripts/screen-state.py` what is happening: `moving` is the film; `title` is the title
   screen itself, matched against a 12×9 grey thumbnail of it (the logo card and the boot
   notices stay far from that thumbnail); anything else still is `still`.
3. **The title.** On the title screen ("Press A and B together") it holds A and B together,
   lets go and looks again, with an A tap in between in case the screen asks for that
   instead. Once the screen changes it moves on.
4. **Table Tennis, all the way through its menus.** `pointer -0.13 -0.30` lands on the
   Table Tennis tile (the fingertip map is `(304,286) + (345,358) * pointer` in the 608×456
   shot); the script clicks it, waits out the slow sport load and the island flight, clicks
   Match on the sport's menu, confirms the how-to card, picks **1 player** on Select Players
   (`pointer -0.52 -0.20`), clears the "no Mii characters" note, clicks the first Mii face
   on Select a Mii (`pointer -0.22 -0.20`), then the Mii warning dialog and the screens
   after it (`Continue` `0.23 0.25`, `Guest OK` `0.31 0.11`, a Playing Style tile). Every
   pointer attempt photographs the screen at the pointer (`at-NN.png`) before A is held, so
   the hand's real position and any hover highlight can be read off the pictures;
   `wait_change` logs the last compare distance when a wait times out. **Run 57 is the
   current wall: the Mii warning dialog ("your data will not be saved") stayed up through
   every click and button press — the route has never got past it to the court.**
5. **The match.** After the Playing Style click it waits for the court to load, then swings
   on the buttons for about two minutes — A, B, up and down in turn, a real gyro + accel
   gesture in `runtime-extra/wsr_swing.c` each time. Every odd round swings on a virtual Pro
   Controller added through SDL (`pad add pro`, `pad hold 1 a|b|dpad_up|dpad_down`), so the
   controller path a real pad takes is tested too; `gameplay.txt` reports `pad_seen` and
   `pad_player` from the run log (both proven in run 57, with `control: virtual controller 1
   rumbles` through the play loop). Photographs every second round, compares two shots 4 s
   apart every fourth one, then six more A swings (the serve) and a last look. `route.txt`
   carries the verdicts (`play 4: moving pale=… changed=…`).
6. **Unlocked + filtered run.** A short second run sets `WII_RECOMP_FPS_LIMIT=0` and
   `WII_RECOMP_FILTER=fxaa+sharp` (the launcher's picture filter), photographs one picture
   through its own control pipe (`shot-filter.png`) and fails the smoke on a
   `stop: vulkan` in either log or a missing picture. Run 57: the filter built and ran
   (`picture filter fxaa+sharp, sharpen 0.60`, ~57 fps on lavapipe, `shot-filter.png`
   written) and the smoke printed `filter pass started, shot written`.
7. **Court check.** Every play shot is compared to a 12×9 thumbnail of the Table Tennis
   court (`screen-state.py --court`); `gameplay.txt` records `court_seen`. With
   `SMOKE_REQUIRE_COURT=1` the step fails when no shot matched the court. (The court's
   thumbnail has not been captured yet — it is in `COURT_THUMB` as zeros until the route
   gets past the Mii warning dialog.)
8. **Bowling probe (second step).** `SMOKE_SPORT=bowling SMOKE_TAG=bowl-` runs the same
   boot → title → sport tiles route, clicks the Bowling tile (row 2 col 4, `pointer 0.45
   -0.30` — proven in run 57, it opens the Bowling menu: **Standard Game** with two locked
   rows below), photographs the menu, then clicks Standard Game (`pointer -0.30 -0.37`
   inside its button) and photographs what follows. Its files are tagged `bowl-`.

## Where the evidence goes

- the `playtest` release: `shot-NN.png` (and `shot-filter.png`, `shot-bowl-NN.png`),
  `route.txt`, `bowl-route.txt`, `fps.txt`, `run.log`, `bowl-run.log`, `textures.txt`,
  `screens.txt`, `thumbs.txt` (the 12×9 grey thumbnail of every shot, for building new
  references), `gameplay.txt`, `status.txt` (`ok` or the FAIL line that stopped the script),
  `run-id.txt`;
- the `smoke-linux` artifact on the run.

`route.txt` is the script's own log of what it sent (`pointer 0.60 -0.45`, `press a`,
`watch 12: moving pale=0.12 changed=0.51`, `after a+b: still pale=0.20 changed=0.44`); the
shots are named in the same order, so a step in the route and a picture line up.
`screens.txt` lists what `screen-state.py` made of each saved shot.

## A slow lens, not a benchmark

lavapipe draws in software: the game runs in slow motion under it (about 0.4× in this port
too). Waits in the script are generous on purpose. The frame-rate numbers in `fps.txt` say
nothing about a real GPU — they are there to catch a change that makes the port ten times
slower, not to judge it.

## The script never waits without a limit

A run of the play test that hangs publishes nothing, so every wait is bounded: the watch
loop stops after `SMOKE_WATCH` seconds (900 by default) even if the game has stopped
answering, the control pipe is opened read-write so the writer cannot block on it, the game
is stopped with SIGTERM, then SIGKILL five seconds later, plus `pkill -9 -x wii-recomp` (GNU
`timeout` forwards SIGTERM and keeps waiting for a child that never answers), and the
workflow caps the smoke step at 40 minutes. The smoke's pictures and logs are uploaded even
when the step fails.
