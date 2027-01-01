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
   Table Tennis tile (the fingertip map is `(306,244) + (352,190) * pointer` in the 608×456
   shot); the script clicks it, waits out the slow sport load and the island flight, clicks
   Match on the sport's menu, confirms the how-to card, picks **1 player** on Select Players
   (`pointer -0.52 -0.20`), clears the "no Mii characters" note, clicks the first Mii face
   on Select a Mii (`pointer -0.22 -0.20`), clicks Continue on the "your data will not be
   saved" warning (`pointer 0.17 0.74`) and OK on Select Players (`pointer 0.41 -0.13`),
   photographing every step, then swings on the buttons.
5. **The match.** After clicking OK on Select Players it waits 45 s for the court to load
   (the load runs up to 80 s on lavapipe and the game queues presses made during it), then
   swings on the buttons for two minutes — A, B, up and down in turn, a real gyro + accel
   gesture in `runtime-extra/wsr_swing.c` each time — photographing every second round and
   comparing two shots 4 s apart every fourth one to see whether the court is alive; then six
   more A swings (the serve) and a last look. `route.txt` carries the verdicts
   (`play 4: moving pale=… changed=…`).

## Where the evidence goes

- the `playtest` release: `shot-NN.png`, `route.txt` (one line per command sent and what the
  screen looked like), `fps.txt`, `run.log`, `textures.txt`, `screens.txt`;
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
