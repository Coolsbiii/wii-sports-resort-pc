# Wii Sports Resort — buttons only, no motion

Wii Sports Resort was built around a swinging Wii Remote and a MotionPlus. This port turns
that into buttons: the runtime hands the game a real gesture for every swing press — a
short gyro burst on the right axis plus the accelerometer kick that goes with it
(`runtime-extra/wsr_swing.c`) — so a keyboard, a mouse and any pad play every sport
without waving anything.

`WII_RECOMP_SWING=0` turns the button swings off (for comparing against the pipe's raw
`gyro x y z`).

## Keyboard and mouse

| Key / button | In the sports |
| --- | --- |
| **`A`** (`E` / `Enter` / left click — the Wii A button) | **Forehand** — the right-hand swing (yaw, right) |
| **`B`** (`Backspace` / right click) | **Backhand** — the left-hand swing (yaw, left) |
| `→` / `D` (D-pad right) | Forehand, the same swing |
| `←` / `A` (D-pad left) | Backhand, the same swing |
| `↑` / `W` (D-pad up) | Topspin / forward pitch swing |
| `↓` / `S` (D-pad down) | Slice / back pitch swing |
| `1` | Shake the remote (the accelerometer shake — wakeboarding, "shake it" prompts) |
| `2` held + a direction | Lean the remote that way (golf backswing, archery draw, wakeboard edge) |
| Mouse | The pointer: menus, the sport map, archery aim |
| `Q` | Shake, as the runtime's own shake key |
| `=` / `-`, `H`, `Space` | + / −, Home, Balance Board |
| `F2` / `F3` | Next attachment / MotionPlus (leave it on) |
| `F11` or `Alt+Enter` | Full screen |

The `A` key and the Wii A button are different things: the letter keys are the Wii's D-pad
(`A` `D` `W` `S`), and `E` / `Enter` is the Wii's A button.

## Controller

Any pad SDL3 knows (Xbox, PlayStation, Switch Pro, Switch 2):

| Button | Action |
| --- | --- |
| Right face button (Xbox B, PS circle, Switch A) | Forehand |
| Bottom face button / ZR (Xbox A, PS cross, Switch B) | Backhand |
| D-pad | The same swings: left/right = backhand/forehand, up/down = topspin/slice |
| Left face button (Xbox X) / `1` | Shake |
| `2` + left/right on the stick or D-pad | Lean |
| Right stick / left stick | Pointer where the sport reads one |
| `+` / `−` / Home | Menu, pause, Home |

A pad's own gyro is ignored on purpose: the button swings are the scheme, so a wired Xbox
pad, a PS pad and a Switch pad all play the same game the same way.

## Which button is which sport

| Sport | What a press does |
| --- | --- |
| Table Tennis | `A` forehand, `B` backhand; hold `Up` for topspin, `Down` for a chop |
| Bowling | `A` bowls the forward swing (the game reads the speed and the line of the yaw), `Down` for the spare-angle back swing |
| Swordplay | `A` / `B` slash right and left, `Up` / `Down` the high and low cuts, `1` to block |
| Golf | `2` + `Left` the backswing, `A` the downswing |
| Archery | Mouse aims, `2` + `Left` draws the bow, `A` releases |
| Frisbee / Basketball / Wakeboarding / Cycling / Canoeing | `A` the throw / shot / paddle, `1` to shake, `2` + a direction to lean |

The full list of what each sport reads is in `runtime-extra/WSR-NOTES.md`; the numbers
(the 200 ms swing, 900°/s peak, 1.8 g accel, 28° lean) are the ones the CI play test
measured and are retuned there, in one block at the top of `wsr_swing.c`.

## Where the bindings live

`play/controllers.ini` (written beside the game on first start; the preset ships in
`play/`). Every key is rebindable there — the swings live on the Wii Remote's own buttons
(`a`, `b`, the D-pad, `1`, `2`), so rebinding those rebinds the swings too.
