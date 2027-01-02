#!/usr/bin/env bash
# Play test: boots the built game under Xvfb with the software Vulkan driver (lavapipe),
# drives it on the runtime's control pipe like a person (A taps, the pointer, button
# swings) and photographs every gate. The runtime recreates its pipe itself (unlink +
# mkfifo), so the writer connects only after the pipe appears.
#
# Environment:
#   SMOKE_SPORT=tennis|bowling   tennis (default): full route to the Table Tennis court and
#                                a play loop; bowling: probe - clicks the Bowling tile and
#                                photographs the sport menu (no further route yet)
#   SMOKE_TAG=<prefix>           prefixes the run's files (bowl-route.txt, shot-bowl-01.png)
#                                so a second sport's probe keeps the main run's files whole
#   SMOKE_REQUIRE_COURT=1        fail unless a shot matched the Table Tennis court
#   SMOKE_CAP / SMOKE_WATCH      seconds the game may run / the watch loop may take
#
# v36 — v35 plus the Continue-step diagnosis (run 57 again sat on the Mii warning dialog
# with every A click and button press doing nothing): every pointer attempt photographs
# the screen at the pointer (at-NN.ppm) before A is held, so the real hand position and
# any hover highlight can be read off the picture; a timed-out wait_change logs the last
# compare's distance; the Bowling probe also clicks Standard Game (-0.30 -0.37) and
# photographs what follows. run 57 confirmed the picture filter works (fxaa+sharp renders
# at ~57 fps on lavapipe, shot-filter written) and the Bowling tile click (0.45 -0.30).
#
# v35 — v34 plus the court proof, the Bowling probe and the route fixes run 56 pointed at:
# snaps wait 60 s (a frame took 33 s); a missing shot or missing reference is never read
# as "same" any more (run 56 lost the whole route after one snap timed out, while the
# clicks themselves worked); the reference for a click is two agreeing shots and click
# waits are 35-45 s; every play shot is checked against the Table Tennis court thumbnail
# (screen-state.py --court) and gameplay.txt records court_seen, so SMOKE_REQUIRE_COURT=1
# fails the step when the route never reaches the court; thumbs.txt keeps the 12x9
# thumbnail of every shot; status.txt carries ok or the first FAIL line; SMOKE_TAG /
# SMOKE_SPORT let a second run probe Bowling without overwriting the first.
#
# v34 — v33 plus the controller and picture-filter checks: a virtual Pro Controller through
# SDL (`pad add pro`) joins as player 1 and swings half the play loop on its own buttons;
# the short unlocked run now also turns the picture filter on (WII_RECOMP_FILTER=fxaa+sharp)
# and photographs the result through its own control pipe, so a crash in the filter pass
# fails the run; gameplay.txt reports pad_seen and pad_player from the run log.
#
# v33 — v32 with the two fixes run 54 pointed at: a shot (snap) now waits up to 35 s for the
# runtime to write it (a 20 s frame left no file, so every screen compare read "unchanged"
# and the script clicked on while the game had already moved on — run 54's dialog closed on
# the first Continue click and the script never saw it); the title holds A and B until the
# screen actually changes; wait_change is defined before the watch loop uses it.
#
# v32 — v31 with the fingertip map re-measured from the drawn hand: fingertip = (304, 286) +
# (345, 358) * pointer (the y scale is nearly double the first estimate — every earlier y
# was too small, so buttons were missed from below). Continue 0.23 0.25, Guest A OK 0.31
# 0.11, Playing Style tiles at 0.31 -0.14 / -0.30 -0.14; the serves park on those tiles.
#
# v31 — v30 with the Guest A OK! points moved onto the button, Playing Style points at the
# tile middles, a hold on the title, and CHANGE_TOLERANCE raised to 14 so hover highlights
# (8-11) do not read as new screens.
#
# v30 — every step is a screen change confirmed by shots, with A held down until the screen
# changes (frames up to 20 s were logged; run 51 stalled on "Playing Style" even with 5 s
# holds, and its "moving" check fired on that screen's animated background). The click
# sequence is explicit: Table Tennis tile → Match → how-to OK → 1 player → Mii note →
# first Mii → warning Continue (grid) → Guest A OK (grid) → Playing Style → match.
#
# v29 — v28 with every A press held 5 s (run 50's frame log shows frames up to 13 s; a 2 s
# hold fell between frames, so OK only took after four rounds), and 12 select rounds. Run 50
# also mapped the rest of the flow: after Continue comes a "Guest A — Change Mii / OK"
# screen, then "Playing Style — Left-handed / Right-handed", then the match loads.
#
# v26 — wait for Xvfb before starting the game: run 46's game exited at once with "stop: no
# window system" because it beat the X server up, and every shot after that was "unknown".
# The writer also stops with a plain line when the control pipe never appears.
#
# v24 — adaptive waits: every click is followed by a wait until the screen actually changes
# (screen-state.py --compare, two 12x9 thumbnails), retried if it does not.
#
# v22 — a writer that cannot hang: the pipe is opened read-write (a FIFO opened write-only
# blocks forever when the game has already gone), and the parent waits for the writer for a
# bounded time before killing it.
#
# v21 — bounded waits: the watch loop stops after a wall-clock cap even if the game stops
# answering, and stopping the game never waits on it: SIGTERM, then SIGKILL five seconds
# later plus pkill, because GNU timeout forwards SIGTERM and keeps waiting for its child.
#
# v20 — watches the opening: the skydive film runs about four minutes on the software
# renderer, so the script photographs the game every few seconds and asks screen-state.py
# whether the picture is moving, still, or the title screen itself ("Press A and B
# together", matched against a thumbnail of it). On the title it holds A and B together,
# photographs the sport select screen, clicks Table Tennis, waits out the load, clicks
# Match, picks 1 player, picks a Mii (Continue on the warning), clicks OK on Select
# Players, then swings on the buttons — each press a real gyro + accel gesture from
# runtime-extra/wsr_swing.c.
set -uo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HERE"
ID=$(python3 -c 'import json; print(json.load(open("game.json"))["id"])')
[ -x "$HERE/play/wii-recomp" ] || { echo "Build play/ first (scripts/setup-linux.sh)"; exit 1; }

TAG=${SMOKE_TAG:-}               # file-name prefix for a second sport's run (e.g. bowl-)
SPORT=${SMOKE_SPORT:-tennis}
ROUTE="smoke/${TAG}route.txt"
LOG="smoke/${TAG}run.log"
UNLOCKED="smoke/${TAG}unlocked.log"
FPS="smoke/${TAG}fps.txt"
SCREENS="smoke/${TAG}screens.txt"
THUMBS="smoke/${TAG}thumbs.txt"
GAMEPLAY="smoke/${TAG}gameplay.txt"
STATUS="smoke/${TAG}status.txt"

mkdir -p smoke
rm -f "smoke/shot-${TAG}"*.ppm "smoke/shot-${TAG}"*.png "smoke/at-${TAG}"*.ppm "smoke/at-${TAG}"*.png "$ROUTE" "$LOG" "$UNLOCKED" "$FPS" \
      "$SCREENS" "$THUMBS" "$GAMEPLAY" "$STATUS" smoke/control smoke/poll-*.ppm smoke/poll-ref*.ppm "smoke/shot-${TAG}filter.ppm"
# The first failure line lands here (and on stdout): the playtest release carries it home
# even when the step's exit code is swallowed by the workflow.
status() { printf '%s\n' "$*" >> "$HERE/$STATUS"; echo "$*"; }

export DISPLAY=:99
Xvfb :99 -screen 0 1280x720x24 >/dev/null 2>&1 &
XVFB_PID=$!
trap 'kill "${GAME_PID:-}" "$XVFB_PID" "${WRITER_PID:-}" 2>/dev/null || true' EXIT
# The game exits at once ("stop: no window system") if it is started before Xvfb listens:
# wait for its socket, then a moment more.
for i in $(seq 1 50); do [ -e /tmp/.X11-unix/X99 ] && break; sleep 0.2; done
sleep 1

ICD=$(ls /usr/share/vulkan/icd.d/lvp_icd*.json 2>/dev/null | head -1 || true)
[ -n "$ICD" ] && export VK_ICD_FILENAMES="$ICD"

export WII_RECOMP_MUTE=1
export WII_RECOMP_SCALE=1
# Let every picture through and show it as soon as it is drawn: on the software Vulkan
# driver the game's 60 Hz pacing otherwise holds the whole game in slow motion.
export WII_RECOMP_FRAMES_UNHELD=1
export WII_RECOMP_SHOW_AT_ONCE=1
export WII_RECOMP_FPS_LOG=1
export WII_RECOMP_FRAME_LOG=1
# Every texture the game decodes is written as a PPM here, so an HD pack can be built from
# the game's own pixels (scripts/make-hd-pack.py, run by the workflow after the smoke).
export WII_RECOMP_TEXTURE_DUMP="$HERE/smoke/textures-dump"
if [ -z "$TAG" ]; then rm -rf "$WII_RECOMP_TEXTURE_DUMP"; fi
mkdir -p "$WII_RECOMP_TEXTURE_DUMP"
PIPE_PATH="$HERE/smoke/control"
export WII_RECOMP_CONTROL="$PIPE_PATH"

CAP=${SMOKE_CAP:-2400}
WATCH_DEADLINE=${SMOKE_WATCH:-900}   # wall-clock cap on the watch loop, seconds
timeout -k 10 "${CAP}s" bash -c 'cd play && exec ./wii-recomp "games/'"$ID"'.wrd"' > "$LOG" 2>&1 &
GAME_PID=$!

# A placeholder with a valid Dolphin-style pack name: the HD loader counts it when the
# first texture is decoded, proving the hook is in the built runtime.
mkdir -p play/mods/textures
: > "play/mods/textures/tex1_128x128_0123456789abcdef_14.png"

route() { echo "$(date +%s) $*" >> "$ROUTE"; }
route "run ${GITHUB_RUN_NUMBER:-local} commit ${GITHUB_SHA:-none} sport $SPORT"

(
  for i in $(seq 1 60); do [ -p "$PIPE_PATH" ] && break; sleep 1; done
  [ -p "$PIPE_PATH" ] || { route "no control pipe: the game exited at startup"; exit 1; }
  # Read-write, so the open never blocks: a FIFO opened for writing alone waits for a
  # reader, and if the game has already exited that wait is forever.
  exec 9<>"$PIPE_PATH"
  route "pipe open"
  # A virtual Pro Controller through SDL, as a person's pad would connect: player 1 takes a
  # pad in controllers.ini, and its buttons feed the same SDL path a real controller does.
  # The play loop swings on it; the run log says whether SDL read it.
  echo "pad add pro" >&9
  route "pad add pro"
  sleep 3
  n=1
  at=1
  shot() { SHOT_FILE=$(printf '%s/smoke/shot-%s%02d.ppm' "$HERE" "$TAG" "$n"); printf 'shot %s/smoke/shot-%s%02d.ppm\n' "$HERE" "$TAG" "$n" >&9; route "shot $n ($1)"; n=$((n + 1)); }
  # Photographs the screen right after the pointer has been moved (before A is held):
  # the drawn hand and any hover highlight say where the pointer really is. Waits for
  # the file so a later snap cannot overwrite the pending shot request.
  at_shot() {  # at_shot <label>
    AT_FILE=$(printf '%s/smoke/at-%s%02d.ppm' "$HERE" "$TAG" "$at")
    at=$((at + 1))
    rm -f "$AT_FILE"
    printf 'shot %s\n' "$AT_FILE" >&9
    for i in $(seq 1 120); do [ -s "$AT_FILE" ] && break; sleep 0.25; done
    route "at shot $(basename "$AT_FILE"): $1"
  }
  # Is this picture the Table Tennis court? Waits for the shot to land first (a shot goes
  # through the control pipe and the frame can take up to 20 s), then asks screen-state.py.
  court_seen=0
  check_court() {  # check_court <ppm path>
    local file=$1
    for i in $(seq 1 140); do [ -s "$file" ] && break; sleep 0.25; done
    [ -s "$file" ] || return 0
    local out
    out=$(python3 scripts/screen-state.py "$file" --court 2>/dev/null | head -1)
    route "court check $(basename "$file"): $out"
    if [ "${out%% *}" = court ]; then
      court_seen=1
    fi
  }
  key() { echo "press $1" >&9; route "press $1"; sleep "${2:-4}"; }
  # A press held long enough for the game to see it: on the software renderer a frame can
  # take seconds (the frame log has shown 13 s frames), and a tap that falls between two
  # frames is missed — that is why run 50's OK button took four rounds of clicks. Five
  # seconds down, then up, then a moment before anything else.
  tap() { echo "hold $1" >&9; sleep 5; echo "release $1" >&9; sleep 0.5; route "tap $1"; }

  # A photograph into a fixed file, waiting until the runtime has written all of it. The
  # shot command goes through the same control pipe as the input, and a frame has taken up
  # to 33 s on the software renderer (run 56's frame log: max 33300 ms) — so this waits up
  # to 60 s for the file, then until its size stops growing. Returns 1 if it was written.
  snap() {  # snap <name>: leaves the path in SNAP
    SNAP="$HERE/smoke/$1"
    rm -f "$SNAP"
    printf 'shot %s\n' "$SNAP" >&9
    local i last=-1 size
    for i in $(seq 1 240); do [ -s "$SNAP" ] && break; sleep 0.25; done
    for i in $(seq 1 60); do
      size=$(stat -c %s "$SNAP" 2>/dev/null || echo 0)
      [ "$size" -gt 0 ] && [ "$size" = "$last" ] && break
      last=$size
      sleep 0.25
    done
    [ -s "$SNAP" ]
  }

  # Look at the screen: two photographs 4 s apart. Prints "<verdict> pale=.. changed=.."
  # where the verdict is moving (the film), title (still and pale: a notice, the logo card
  # or "Press A and B together") or still (stopped, not pale).
  screen_now() {
    snap poll-a.ppm
    sleep 4
    snap poll-b.ppm
    local out verdict
    out=$(python3 scripts/screen-state.py "$HERE/smoke/poll-a.ppm" "$HERE/smoke/poll-b.ppm" --stats 2>/dev/null | tr '\n' ' ')
    verdict=${out%% *}
    [ -n "$verdict" ] || verdict=unknown
    echo "$verdict ${out#* }"
  }

  # Wait for the screen to change from the reference shot (a menu opened, a dialog came
  # up, the court loaded). Prints the verdict in CHANGED. A pointer move does not count.
  # The limit is wall-clock seconds (SECONDS), not a count of loops: a snap can take up to
  # 60 s when the game is in a long frame. A missing picture (snap timed out) or a missing
  # reference is NEVER read as "same": run 56 lost the whole route after one snap failed,
  # because every compare against a missing file said "unchanged" while the clicks worked.
  wait_change() {  # wait_change <ref.ppm> <timeout seconds>
    local ref=$1 limit=$2 deadline out last="no compare yet"
    deadline=$((SECONDS + limit))
    CHANGED=same
    if [ ! -s "$ref" ]; then
      route "wait_change: reference $ref is missing, cannot compare"
      return 1
    fi
    while [ "$SECONDS" -lt "$deadline" ]; do
      if ! snap poll-c.ppm; then
        last="shot did not arrive"
        route "wait_change: shot did not arrive within 60 s, still waiting"
        continue
      fi
      out=$(python3 scripts/screen-state.py "$ref" "$HERE/smoke/poll-c.ppm" --compare 2>/dev/null | head -1)
      last=${out:-compare failed}
      if [ "${out%% *}" = changed ]; then
        CHANGED=changed
        route "screen changed after $((limit - (deadline - SECONDS)))s (${out#* })"
        return 0
      fi
    done
    route "screen unchanged after ${limit}s (last: $last)"
    return 1
  }

  # 1. Boot: the health notice and the wrist strap notice. Tap A through them.
  sleep 8
  shot boot
  for step in 1 2 3 4 5 6; do key a 4; done
  shot "after boot"

  # 2. The opening film, then the title sequence. Watch the screen until the film has
  #    played (moving pictures) and the title screen itself answers to A and B together.
  #    A still screen that is not the title (the logo card, a fade) gets a gentle tap.
  seen_motion=0
  advanced=0
  still_taps=0
  tries=0
  watch_start=$SECONDS
  while [ "$tries" -lt 90 ] && [ $((SECONDS - watch_start)) -lt "$WATCH_DEADLINE" ]; do
    tries=$((tries + 1))
    now=$(screen_now)
    verdict=${now%% *}
    route "watch $tries: $now"
    if [ "$verdict" = moving ]; then
      seen_motion=1
      continue
    fi
    if [ "$seen_motion" = 0 ]; then
      # A boot notice before the film: A moves it on.
      echo "press a" >&9
      sleep 2
      continue
    fi
    if [ "$verdict" = title ]; then
      # The title screen ("Press A and B together"): hold both until the screen changes
      # (the game can take many seconds to run the frame that sees it), then let go.
      snap poll-ref.ppm
      echo "hold a" >&9
      echo "hold b" >&9
      route "hold a + b (title screen)"
      if wait_change "$HERE/smoke/poll-ref.ppm" 12; then
        echo "release a" >&9
        echo "release b" >&9
        sleep 2
        shot "title $tries"
        advanced=1
        break
      fi
      echo "release a" >&9
      echo "release b" >&9
      sleep 3
      shot "title $tries"
      now2=$(screen_now)
      route "after a+b: $now2"
      if [ "${now2%% *}" != title ]; then
        advanced=1
        break
      fi
      echo "press a" >&9
      route "tap a (title stayed)"
      sleep 3
      now3=$(screen_now)
      route "after a: $now3"
      if [ "${now3%% *}" != title ]; then
        advanced=1
        break
      fi
      continue
    fi
    # A still screen that is not the title screen: the logo card, a fade, a notice. Tap
    # A every other pass — never A and B together, which would start the title screen
    # the moment it shows up, before the next photograph could see it. Twelve taps are
    # plenty for the boot notices; after that the watch only looks.
    if [ $((tries % 2)) -eq 0 ] && [ "$still_taps" -lt 12 ]; then
      echo "press a" >&9
      route "still screen: tap a"
      still_taps=$((still_taps + 1))
    fi
    sleep 3
  done
  route "watch done: seen_motion=$seen_motion advanced=$advanced tries=$tries"

  # 3-6. From the sport tiles to the match, one screen at a time. Each click sets the
  #    pointer, holds A down, and keeps it down until the screen actually changes (the game
  #    can go 20 s without a frame on the software renderer, and a press that starts and
  #    ends between two frames is never seen), then lets go. A point that does not change
  #    the screen is followed by the next point in the list, up to the tries given.
  #
  #    The fingertip map, measured from the drawn hand: fingertip = (304, 286) + (345, 358)
  #    * pointer in the 608x456 shot. Points used below:
  #      sport tiles: Table Tennis tile (259, 179) -> -0.13 -0.30; Bowling (row 2 col 4,
  #        (459, 179)) -> 0.45 -0.30
  #      sport menu Match -0.13 -0.30; how-to OK / 1 player / Mii note -0.52 -0.20
  #      Select a Mii first face -0.22 -0.20
  #      warning Continue (383, 377) -> 0.23 0.25
  #      Guest A OK! (412, 327) -> 0.31 0.11
  #      Playing Style Right/Left-handed (412, 235) -> 0.31 -0.14 / -0.30 -0.14
  # The reference picture for the next click: two photographs taken back to back that
  # agree, so a fade or a half-drawn screen is never the baseline (a change measured from
  # a fade would fire on the next screen's first frame).
  settle_ref() {
    local i out
    for i in 1 2 3 4; do
      snap poll-ref.ppm || return 1
      snap poll-ref2.ppm || return 1
      out=$(python3 scripts/screen-state.py "$HERE/smoke/poll-ref.ppm" "$HERE/smoke/poll-ref2.ppm" --compare 2>/dev/null | head -1)
      [ "${out%% *}" = same ] && return 0
      cp -f "$HERE/smoke/poll-ref2.ppm" "$HERE/smoke/poll-ref.ppm"
    done
    return 0
  }
  click_hold_until() {  # click_hold_until <label> <timeout s> <tries> <px py> [<px py> ...]
    local label=$1 limit=$2 tries=$3
    shift 3
    local points=("$@") p attempt
    if ! settle_ref; then
      route "$label: reference shot did not arrive, retrying"
      settle_ref || true
    fi
    [ -s "$HERE/smoke/poll-ref.ppm" ] || route "$label: no reference shot (changes will not be seen)"
    for attempt in $(seq 1 "$tries"); do
      for p in "${points[@]}"; do
        printf 'pointer %s\n' "$p" >&9
        route "$label: pointer $p + A held (try $attempt)"
        sleep 2
        at_shot "$label pointer $p try $attempt"
        echo "hold a" >&9
        if wait_change "$HERE/smoke/poll-ref.ppm" "$limit"; then
          echo "release a" >&9
          route "$label: changed at $p"
          sleep 1
          return 0
        fi
        echo "release a" >&9
        sleep 1
      done
    done
    route "$label: no screen change"
    return 1
  }

  sleep 8
  shot "sport select"
  sleep 55
  shot "sport tiles"
  if [ "$SPORT" = bowling ]; then
    # Bowling probe: click the Bowling tile (row 2, col 4: pointer 0.45 -0.30), photograph
    # the sport menu, then click Standard Game (its button spans (115..497, 120..185), so
    # pointer -0.30 -0.37 sits well inside it) and photograph whatever comes next.
    click_hold_until "Bowling" 25 4 "0.45 -0.30"
    for i in 1 2 3; do
      sleep 15
      shot "bowl menu $i"
    done
    click_hold_until "Standard Game" 40 3 "-0.30 -0.37" "-0.10 -0.37" "-0.40 -0.37"
    for i in 1 2 3; do
      sleep 15
      shot "bowl next $i"
    done
    route "bowling probe done"
    echo "power" >&9; route "power"
    exit 0
  fi
  click_hold_until "Table Tennis" 40 3 "-0.13 -0.30"
  shot "tennis menu"
  click_hold_until "Match" 40 3 "-0.13 -0.30"
  shot "how-to"
  click_hold_until "how-to OK" 35 2 "-0.52 -0.20"
  shot "select players"
  click_hold_until "1 player" 35 2 "-0.52 -0.20"
  shot "after 1 player"
  click_hold_until "Mii note" 35 2 "-0.52 -0.20"
  shot "select a mii"
  click_hold_until "first Mii" 45 3 "-0.22 -0.20"
  shot "mii warning"
  click_hold_until "Continue" 45 2 "0.23 0.25" "0.23 0.20" "0.23 0.30"
  shot "after continue"
  click_hold_until "Guest OK" 45 2 "0.31 0.11" "0.31 0.08" "0.31 0.14"
  shot "after ok"
  click_hold_until "Playing style" 45 2 "0.31 -0.14" "-0.30 -0.14" "0.31 -0.10"
  shot "after style"
  # 7. The match. Keep swinging on the buttons for two minutes: every press is a real
  #    gyro + accel swing (runtime-extra/wsr_swing.c) and A serves too. Two photographs
  #    4 s apart every fourth round say whether the court is alive (moving); every saved
  #    shot is checked against the court thumbnail (court_seen).
  sleep 10
  moving_seen=0
  pad_swings=0
  for round in $(seq 1 14); do
    case $((round % 4)) in
      1) swing=a ;;
      2) swing=b ;;
      3) swing=up ;;
      *) swing=down ;;
    esac
    if [ $((round % 2)) -eq 1 ]; then
      # Odd rounds swing on the virtual controller (the SDL pad path): its buttons reach
      # the same button swing a keyboard's do.
      case "$swing" in
        a) padbtn=a ;;
        b) padbtn=b ;;
        up) padbtn=dpad_up ;;
        *) padbtn=dpad_down ;;
      esac
      echo "pad hold 1 $padbtn" >&9
      sleep 5
      echo "pad release 1 $padbtn" >&9
      sleep 0.5
      pad_swings=$((pad_swings + 1))
      route "play $round: pad swing $padbtn"
    else
      tap "$swing"
      route "play $round: button swing $swing"
    fi
    sleep 5
    if [ $((round % 2)) -eq 0 ]; then
      shot "play $round"
      check_court "$SHOT_FILE"
    fi
    if [ $((round % 4)) -eq 0 ]; then
      now=$(screen_now)
      route "play $round: $now"
      [ "${now%% *}" = moving ] && moving_seen=1
    fi
  done
  # Serve and rally: six more A swings a few seconds apart, with the pointer parked on OK
  # and on Continue in turn (if the dialog or Select Players is somehow still up, the A
  # swing confirms it), every third on the virtual pad, then a last look at the court.
  for serve in 1 2 3 4 5 6; do
    if [ $((serve % 2)) -eq 1 ]; then
      echo "pointer 0.31 -0.14" >&9
    else
      echo "pointer -0.30 -0.14" >&9
    fi
    sleep 1
    if [ $((serve % 3)) -eq 0 ]; then
      echo "pad hold 1 a" >&9
      sleep 5
      echo "pad release 1 a" >&9
      sleep 0.5
      pad_swings=$((pad_swings + 1))
      route "serve $serve: pad swing a"
    else
      tap a
      route "serve $serve: button swing a"
    fi
    sleep 3
  done
  shot "play final"
  check_court "$SHOT_FILE"
  now=$(screen_now)
  route "play final: $now"
  [ "${now%% *}" = moving ] && moving_seen=1
  pad_log=$(grep -ac "virtual controller 1 is a Virtual Pro Controller" "$HERE/$LOG" 2>/dev/null || true)
  pad_log=${pad_log:-0}
  pad_player=$(grep -a "is player 1" "$HERE/$LOG" 2>/dev/null | wc -l)
  pad_seen=$([ "$pad_log" -gt 0 ] && echo yes || echo no)
  pad_joined=$([ "${pad_player:-0}" -gt 0 ] && echo yes || echo no)
  route "gameplay: moving_seen=$moving_seen court_seen=$court_seen pad_swings=$pad_swings pad_seen=$pad_seen pad_player=$pad_joined"
  printf 'moving_seen=%s\ncourt_seen=%s\npad_swings=%s\npad_seen=%s\npad_player=%s\n' \
    "$moving_seen" "$court_seen" "$pad_swings" "$pad_seen" "$pad_joined" > "$HERE/$GAMEPLAY"
  echo "power" >&9; route "power"
) &
WRITER_PID=$!

# Wait for the writer (the route takes a few minutes after the watch loop) but not for
# ever: the writer is bounded by its own deadlines, and this is the belt to that.
WRITER_DEADLINE=$((SECONDS + WATCH_DEADLINE + 1200))
while kill -0 "$WRITER_PID" 2>/dev/null && [ "$SECONDS" -lt "$WRITER_DEADLINE" ]; do sleep 2; done
kill -9 "$WRITER_PID" 2>/dev/null || true
wait "$WRITER_PID" 2>/dev/null || true
# Stop the game: ask, then insist. GNU timeout forwards SIGTERM and waits for its child to
# exit, so a game that does not answer SIGTERM would hang here forever; give it five
# seconds, then SIGKILL both the wrapper and any wii-recomp still running.
kill "$GAME_PID" 2>/dev/null || true
for i in $(seq 1 5); do kill -0 "$GAME_PID" 2>/dev/null || break; sleep 1; done
kill -9 "$GAME_PID" 2>/dev/null || true
pkill -9 -x wii-recomp 2>/dev/null || true
wait "$GAME_PID" 2>/dev/null || true
rm -f smoke/poll-a.ppm smoke/poll-b.ppm smoke/poll-c.ppm smoke/poll-ref.ppm smoke/poll-ref2.ppm

# Frame-rate unlock check (WII_RECOMP_FPS_LIMIT=0): a short second run without the
# unheld-frame and control-pipe switches the main run uses. It must start the unlock and
# stay up; the highest fps it reached goes into the report. The picture filter
# (WII_RECOMP_FILTER=fxaa+sharp, the launcher's fxaa+sharp filter) is on for this run and
# one photograph is taken through a control pipe of its own, so the filter pass is proven
# to draw and not to crash. (Only the main run: a tagged probe skips it.)
if [ -z "$TAG" ]; then
  FILTER_PIPE="$HERE/smoke/control2"
  rm -f "$FILTER_PIPE" "smoke/shot-${TAG}filter.ppm"
  (
    cd play
    env -u WII_RECOMP_FRAMES_UNHELD -u WII_RECOMP_SHOW_AT_ONCE -u WII_RECOMP_FRAME_LOG \
        WII_RECOMP_FPS_LIMIT=0 WII_RECOMP_FPS_LOG=1 WII_RECOMP_FILTER=fxaa+sharp WII_RECOMP_CONTROL="$FILTER_PIPE" \
        timeout -k 5 75s ./wii-recomp "games/$ID.wrd"
  ) > "$UNLOCKED" 2>&1 &
  UNLOCKED_PID=$!
  for i in $(seq 1 120); do [ -p "$FILTER_PIPE" ] && break; sleep 0.5; done
  if [ -p "$FILTER_PIPE" ]; then
    exec 8<>"$FILTER_PIPE"
    sleep 28
    printf 'shot %s/smoke/shot-%sfilter.ppm\n' "$HERE" "$TAG" >&8
    for i in $(seq 1 240); do [ -s "smoke/shot-${TAG}filter.ppm" ] && break; sleep 0.25; done
    sleep 1
    echo "power" >&8
    exec 8<&-
  fi
  wait "$UNLOCKED_PID" 2>/dev/null || true
fi

echo "--- run log highlights:"
grep -aE "drive:|title |running from|vi:|panic|fatal|crash|stop:|motionplus|MotionPlus|controllers|gap:|swing" "$LOG" | head -40 || true
echo "--- last lines:"
tail -n 8 "$LOG" || true
for ppm in smoke/shot-${TAG}*.ppm smoke/at-${TAG}*.ppm; do
  [ -f "$ppm" ] && python3 scripts/ppm2png.py "$ppm"
done
grep -aE '^(textures: game|textures: replaced)' "$LOG" | sort -u > "smoke/${TAG}textures.txt" || true
echo "--- what each picture looks like (screen-state.py):"
for ppm in smoke/shot-${TAG}*.ppm smoke/at-${TAG}*.ppm; do
  [ -f "$ppm" ] || continue
  echo "$(basename "$ppm"): $(python3 scripts/screen-state.py "$ppm" 2>/dev/null || echo unknown)"
done | tee "$SCREENS"
echo "--- screen thumbnails (12x9 grey, screen-state.py --thumb):"
for ppm in smoke/shot-${TAG}*.ppm smoke/at-${TAG}*.ppm; do
  [ -f "$ppm" ] || continue
  echo "$(basename "$ppm"): $(python3 scripts/screen-state.py "$ppm" --thumb 2>/dev/null || echo unknown)"
done | tee "$THUMBS"
{
  grep -a '^fps ' "$LOG" | awk '{ v=$2+0; s+=v; n++; if (n==1 || v<min) min=v; if (v>max) max=v } END { if (n) printf "frames per second (FPS_LOG, %d s): avg %.1f, min %.1f, max %.1f\n", n, s/n, min, max; else print "fps: no FPS_LOG lines in the log" }'
  grep -a '^frame ' "$LOG" | awk '{ print $2+0 }' | sort -n > "smoke/${TAG}frame-times.txt"
  awk 'NR==1 { min=$1 } { a[NR]=$1; s+=$1 } END { if (NR) { p95=a[int(NR*0.95)]; if (p95=="") p95=a[NR]; printf "frame time (FRAME_LOG, %d frames): avg %.2f ms, p95 %.2f ms, max %.2f ms\n", NR, s/NR, p95, a[NR] } else print "frame time: no FRAME_LOG lines in the log" }' "smoke/${TAG}frame-times.txt"
  printf 'slow frames over 20 ms: %s\n' "$(grep -ac '^slow frame ' "$LOG" || true)"
  if [ -z "$TAG" ]; then
    UNLOCKED_MAX=$( (grep -a '^fps ' "$UNLOCKED" || true) | awk '{ v=$2+0; if (v>m) m=v } END { printf "%.1f", m+0 }')
    printf 'unlocked run (WII_RECOMP_FPS_LIMIT=0, up to 75 s): max fps %s, %s\n' "$UNLOCKED_MAX" \
      "$(grep -aq 'vi: frame rate unlocked' "$UNLOCKED" && echo 'unlock started' || echo 'NO unlock line')"
    printf 'picture filter (WII_RECOMP_FILTER=fxaa+sharp): %s, %s\n' \
      "$(grep -aq 'picture filter fxaa+sharp' "$UNLOCKED" && echo 'filter pass started' || echo 'NO filter line')" \
      "$([ -s "smoke/shot-${TAG}filter.ppm" ] && echo 'shot written' || echo 'NO shot')"
  fi
} | tee "$FPS"
if grep -aqE "game panic|game fatal error" "$LOG"; then
  status "FAIL: the game reported an error (see $LOG)"
  exit 1
fi
if [ -z "$TAG" ]; then
  if grep -aqE "game panic|game fatal error" "$UNLOCKED"; then
    status "FAIL: the unlocked run reported an error (see $UNLOCKED)"
    exit 1
  fi
  grep -aq 'vi: frame rate unlocked' "$UNLOCKED" || { status "FAIL: the frame-rate unlock did not start"; exit 1; }
  if grep -aq 'stop: vulkan' "$LOG" "$UNLOCKED"; then
    status "FAIL: the Vulkan backend stopped (see $LOG / $UNLOCKED)"
    exit 1
  fi
  [ -s "smoke/shot-${TAG}filter.ppm" ] || { status "FAIL: the filtered run (WII_RECOMP_FILTER=fxaa+sharp) wrote no picture"; exit 1; }
  if [ "${SMOKE_REQUIRE_COURT:-0}" = 1 ] && ! grep -q '^court_seen=1' "$GAMEPLAY"; then
    status "FAIL: the play test never saw the Table Tennis court (SMOKE_REQUIRE_COURT=1)"
    exit 1
  fi
  if grep -aq 'picture filter' "$UNLOCKED" && grep -aqE 'picture filter (failed|shader|pipeline)' "$UNLOCKED"; then
    status "FAIL: the picture filter did not build (see $UNLOCKED)"
    exit 1
  fi
else
  if grep -aq 'stop: vulkan' "$LOG"; then
    status "FAIL: the Vulkan backend stopped (see $LOG)"
    exit 1
  fi
fi
SHOTS=$(ls smoke/shot-${TAG}*.png 2>/dev/null | wc -l)
echo "Screenshots written: $SHOTS"
[ "$SHOTS" -gt 0 ] || { status "FAIL: no screenshots were written ($TAG)"; exit 1; }
status "ok"
