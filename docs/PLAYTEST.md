# Play test — what `scripts/smoke-linux.sh` does and how to read it

CI runs it on every push, on the built Linux game, with no screen and no GPU: Xvfb +
Mesa's software Vulkan (lavapipe). It drives the console the way the runtime's control pipe
takes input (`WII_RECOMP_CONTROL`), photographs each gate and writes the frame times.

## What it does

1. **Boot.** Taps A every few seconds through the strap notice, the MotionPlus screen, the
   save prompt and the title, photographing as it goes.
2. **The island map.** Sweeps the pointer over a 3×3 grid, pressing A at each spot, and
   photographs what each press opens (B backs out between spots).
3. **Into a sport and a swing.** Taps A through whatever opened, then swings the simulated
   remote about each of its axes in turn (the pipe's `gyro x y z`, degrees a second, plus
   `accel`) and photographs after each.

## Where the evidence goes

- the `playtest` release: `shot-NN.png`, `route.txt` (one line per command sent),
  `fps.txt`, `run.log`, `textures.txt`;
- the `smoke-linux` artifact on the run.

`route.txt` is the script's own log of what it sent (`pointer 0.55 -0.30`, `press a`,
`swing 3 (gyro 0 900 0)`); the shots are named in the same order, so a step in the route
and a picture line up.

## A slow lens, not a benchmark

lavapipe draws in software: the game runs in slow motion under it (Mario Sports Mix measured
about 0.4×). Waits in the script are generous on purpose. The frame-rate numbers in
`fps.txt` say nothing about a real GPU — they are there to catch a change that makes the port
ten times slower, not to judge it.
