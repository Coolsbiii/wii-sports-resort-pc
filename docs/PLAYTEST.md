# Play test — what `scripts/smoke-linux.sh` does and how to read it

CI runs it on every push, on the built Linux game, with no screen and no GPU: Xvfb +
Mesa's software Vulkan (lavapipe). It drives the console the way the runtime's control pipe
takes input (`WII_RECOMP_CONTROL`), photographs each gate and writes the frame times.

## What it does

1. **Boot.** Taps A through the health notice and the wrist strap notice.
2. **The opening film.** It runs about four minutes on the software renderer (the game
   drops to about 0.4× speed), and any input is ignored while it plays. So the script
   photographs the game every few seconds (two pictures 4 s apart) and asks
   `scripts/screen-state.py` what is happening: `moving` is the film; a still pale screen
   is the title sequence — the "Wii Sports Resort" logo card, then the title screen
   ("Press A and B together").
3. **The title.** On a still title screen it holds A and B together, lets go and looks
   again, with an A tap in between in case the screen asks for that instead. Once the
   screen changes it moves on.
4. **The sport map.** Photographs what opened, moves the pointer over a 3×3 grid across
   it, clicks A at each spot and photographs what each click opens.
5. **Button swings.** Presses A, B, up and down on the remote — each press becomes a real
   gyro + accel gesture in `runtime-extra/wsr_swing.c` — and photographs after each.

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
