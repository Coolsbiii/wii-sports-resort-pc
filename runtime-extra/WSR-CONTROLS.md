# Wii Sports Resort — buttons only, no motion

Every sport on the disc played on buttons. The runtime hands the game a real gesture for
each swing press — a diagonal swing of yaw and pitch at 900°/s over 200 ms with the
accelerometer kick that goes with it (`runtime-extra/wsr_swing.c`) — so a keyboard, a mouse
and any pad play every event without waving anything. `WII_RECOMP_SWING=0` turns the button
swings off.

## The buttons

| Key | Pad (Xbox / PS / Switch) | Gesture |
| --- | --- | --- |
| `E` / `Enter` / left click | right face button | **A** — the right-hand swing (forehand), diagonal up-right |
| `Backspace` / right click | bottom face / ZR | **B** — the left-hand swing (backhand), diagonal up-left |
| `D` / `→` | D-pad right | the same right-hand swing |
| `A` / `←` | D-pad left | the same left-hand swing |
| `W` / `↑` | D-pad up | the **forward** swing — bowl, throw, shoot, golf downswing |
| `S` / `↓` | D-pad down | the **back** swing — slice, chop, backswing |
| `1` (tap or hold) | left face / X | shake the remote; held, it shakes steadily (pedalling, paddling) |
| `F` / `V` (ZL / ZR) | left / right trigger | lean the remote left / right (edge, draw, twist, bank) |
| `2` held + `←` / `→` | ZL + stick / D-pad | the same lean, on the chord |
| Mouse | right stick | the pointer: menus, the sport map, archery aim |
| `Q` | R shoulder | the runtime's own shake |
| `Space` | — | Balance Board step |
| `F2` / `F3` | — | next attachment / MotionPlus |
| `F11` or `Alt+Enter` | — | full screen |

The letter keys `A` `D` `W` `S` are the Wii's D-pad; the Wii's own A button is `E` / `Enter`.

## Every sport, every event

| Sport | Event | What to press |
| --- | --- | --- |
| **Swordplay** | Duel | `A` / `B` slash right and left, `W` / `S` the high and low cuts, `1` to block a blow |
| | Speed Slice | the same, matching the referee's called direction: the right button for right, the left for left |
| | Showdown | `A` / `B` / `W` / `S` at the direction the incoming Mii is on |
| **Wakeboarding** | Wakeboarding | `2` + `←` / `→` the edge, `W` the jump off the wake, `1` the spin |
| **Frisbee** | Frisbee Dog | `A` / `B` the throw, `2` + `←` / `→` to steer the disc left or right |
| | Frisbee Golf | `A` the throw, `W` the long throw, `S` the short one |
| **Archery** | Archery | mouse aims, `2` + `←` draws the bow, `A` releases, `S` lowers the aim |
| **Basketball** | 3-Point Contest | `W` shoots, `A` / `B` the left and right shots |
| | Pickup Game | `A` pass, `B` shoot, `W` jump shot, `1` block |
| **Table Tennis** | Match | `A` forehand, `B` backhand, `W` topspin, `S` chop |
| | Return Challenge | the same — one button per return, `W` to loop it back |
| **Bowling** | Standard Game | `W` the delivery (the forward arc), `S` the backswing, `2` + `←` / `→` to angle the line |
| | 100-Pin Game | the same; `A` / `B` adds the right or left hook |
| | Spin Control | `2` + `←` / `→` spins the ball, `W` delivers |
| **Golf** | 3 Holes / 9 Holes | `2` + `←` the backswing, `W` the downswing; `A` / `B` aim right or left |
| **Cycling** | Road Race / VS | hold `1` to pedal, `2` + `←` / `→` to steer, `W` the standing sprint |
| **Canoeing** | Canoeing | `A` / `B` paddle right and left, hold `1` to paddle steadily on the same side, `W` the big stroke |
| **Power Cruising** | Slalom Gate / VS | `2` + `←` / `→` twists the handlebar (the Nunchuk attachment), `W` throttle, `S` brake |
| **Air Sports** | Island Flyover | mouse flies the plane (the pointer), `W` speed up, `S` slow down, `1` the flare |
| | Skydive | mouse steers, `W` / `S` fall faster or slower, `A` / `B` the ring's direction, `1` the pose |
| | Dogfight | mouse aims, `W` boost, `A` the cannon |
| | Air Sports (2 players) | player 1 the pointer and the keys above; player 2 on a pad: right stick aims, right face boost, bottom face fire |

## Which button is which sport

One rule underneath: **`A` swings right, `B` swings left, `W` swings forward, `S` swings
back**, and `F` / `V` (or `2` + a direction) leans the remote. Whatever a sport reads — yaw
for a tennis hit, pitch for the bowl, the whole arc for a sword slash — the diagonal swing
feeds it.

The axes and signs are tuned against the CI play test. If a sport turns out to read the other
way round (a forehand the game calls a backhand), it is one sign in `wsr_swing.c`'s mix
table and a line in `WSR-NOTES.md` saying which sport and which shot said so.

## Where the bindings live

`play/controllers.ini` (written beside the game on first start; the preset ships in `play/`).
The swings sit on the Wii Remote's own buttons — the A and B buttons, the D-pad, `1`, `2` —
so rebinding those rebinds the swings too. `runtime-extra/WSR-CONTROLS.md` is this file;
the launcher's **Controls…** row repeats the short table.
