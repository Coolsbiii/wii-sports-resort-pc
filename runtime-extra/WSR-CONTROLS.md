# Wii Sports Resort — keyboard, mouse and controller

Every sport in Wii Sports Resort is played by swinging a Wii Remote, so the port gives the remote
three things: the **pointer** (the mouse, or a pad's right stick / gyro), the **buttons**, and the
**motion** — the swing, which is what the game's MotionPlus reports. `controllers.ini` beside the
build binds them; the launcher's **Controls…** row repeats this table.

## Keyboard and mouse

| Key / button | Wii Remote |
| --- | --- |
| Mouse | Pointer, aim |
| Left click or `E` / `Enter` | A — confirm, hold and flick to swing |
| Right click or `Backspace` | B — cancel, back |
| `W` `A` `S` `D` or arrows | D-pad and sticks |
| `Q` | Shake / swing the remote (the swing gesture) |
| `1`, `2` | Buttons 1 and 2 |
| `=` / `-` | + / − |
| `H` | Home |
| `C`, `Z` | Nunchuk C / Z (Power Cruising) |
| `F2` | Next attachment (none / Nunchuk / Classic) |
| `F3` | MotionPlus on / off |
| `Space` | Balance Board step |
| `F11` or `Alt+Enter` | Full screen |

## Controller

Any controller SDL3 knows (Xbox, PlayStation, Switch Pro, Switch 2) drives the same simulated remote.

| Button | Wii Remote |
| --- | --- |
| Left stick | D-pad and sticks |
| Right stick | Pointer (click the right stick to recentre) |
| Right face button (Xbox B, PS circle, Switch A) | A |
| Bottom face or ZR | B |
| `R` shoulder | Shake / swing the remote |
| `L` shoulder / `ZL` | Nunchuk C / Z (Power Cruising) |
| D-pad | D-pad |
| Start / Back | + / − |
| Guide / Home | Home |

## MotionPlus and the Nunchuk

`motionplus = yes` is set for all four players in the shipped `controllers.ini` and by the launcher:
every sport asks the remote for a MotionPlus. A pad with a gyro feeds it from the pad's gyro; a pad
without one uses the swing button (`R` shoulder / `Q`).

Power Cruising is the one sport that wants a **Nunchuk** plugged into the remote. The launcher's
"Player N's remote" row writes `attachment = nunchuk` into `controllers.ini` for that player; the
Nunchuk's stick becomes the throttle and `C`/`Z` its two buttons.

## Where the bindings live

`play/controllers.ini` (written beside the game on first start; the preset ships in `play/`). Every
key is rebindable there; the runtime names the line and stops on a line it cannot read.
