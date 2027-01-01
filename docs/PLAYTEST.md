# Play test — what `scripts/smoke-linux.sh` does and how to read it

CI runs it on every push, on the built Linux game, with no screen and no GPU: Xvfb +
Mesa's software Vulkan (lavapipe). It drives the console the way the runtime's control pipe
takes input (`WII_RECOMP_CONTROL`), photographs each gate and writes the frame times.

## What it does

1. **Boot.** Taps A through the strap notice, the MotionPlus screen and the save prompt.
2. **The opening skydive.** The film runs about 4½ minutes on the software renderer, so the
   script photographs the game every few seconds (two pictures 5 s apart) and asks
   `scripts/screen-state.py` whether the title screen ("Press A and B together") is up — it
   looks for the title's pale panel and for a picture that has stopped moving — instead of
   guessing how long the film takes.
3. **The title.** Holds A and B together (the title only takes both at once), lets go, and
   looks again until the screen has changed.
4. **The sport map.** Photographs the map, moves the pointer over a 3×3 grid across it,
   clicks A at each spot and photographs what each click opens.
5. **Button swings.** Presses A, B, up and down on the remote — each press becomes a real
   gyro + accel gesture in `runtime-extra/wsr_swing.c` — and photographs after each.

## Where the evidence goes

- the `playtest` release: `shot-NN.png`, `route.txt` (one line per command sent and what the
  screen looked like), `fps.txt`, `run.log`, `textures.txt`, `screens.txt`;
- the `smoke-linux` artifact on the run.

`route.txt` is the script's own log of what it sent (`pointer 0.40 -0.30`, `press a`,
`watch 12: other pale=0.12 changed=0.51`); the shots are named in the same order, so a step
in the route and a picture line up. `screens.txt` lists what `screen-state.py` made of each
saved shot.

## A slow lens, not a benchmark

lavapipe draws in software: the game runs in slow motion under it (about 0.4× in this port
too). Waits in the script are generous on purpose. The frame-rate numbers in `fps.txt` say
nothing about a real GPU — they are there to catch a change that makes the port ten times
slower, not to judge it.
