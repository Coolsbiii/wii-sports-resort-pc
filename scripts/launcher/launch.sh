#!/usr/bin/env bash
# Wii Sports Resort launcher: press Enter to play, or pick a setting from the short menu.
#
#   play/launch.sh
#
# The settings live in launcher.ini beside this script; the controller attachments and the
# MotionPlus switch are written into controllers.ini, so nothing is hand-edited. The
# defaults are what the port does without a launcher: 2x (how the build was made),
# windowed, sound on, no attachment, MotionPlus on every remote.
set -uo pipefail

PLAY=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$PLAY"
CONFIG="$PLAY/launcher.ini"
CONTROLLERS="$PLAY/controllers.ini"

PICTURE=4
FULLSCREEN=no
SOUND=yes
MOTIONPLUS=yes
PROFILE=default
FRAMERATE=60
FILTER=off
SAVE_CHOICE=current
ATTACH=(none none none none)  # players 1 to 4

trim() { local s=$1; s=${s#"${s%%[![:space:]]*}"}; s=${s%"${s##*[![:space:]]}"}; printf '%s' "$s"; }

valid_picture() { case "$1" in 1|2|5/2|3/1|4) return 0 ;; esac; return 1; }
valid_yes_no() { [ "$1" = yes ] || [ "$1" = no ]; }
valid_attachment() { case "$1" in none|nunchuk|classic) return 0 ;; esac; return 1; }
valid_profile() { case "$1" in default|tennis|bowl|golf|sword|spin) return 0 ;; esac; return 1; }
PROFILES=(default tennis bowl golf sword spin)
PROFILE_NAMES=('default (all-round)' 'tennis (snappy, pure yaw)' 'bowl (long forward arc)' 'golf (slow pitch, long lean)' 'sword (hard diagonal)' 'spin (roll-heavy)')
FRAMERATES=(60 30 0)
FRAMERATE_NAMES=('60 (the game own rate)' '30' 'Unlimited (as fast as the PC draws)')
valid_framerate() { case "$1" in 60|30|0) return 0 ;; esac; return 1; }
FILTERS=(off fxaa sharp fxaa+sharp)
FILTER_NAMES=('off (as the Wii drew it)' 'fxaa (smooth jagged edges)' 'sharp (crisper picture)' 'fxaa+sharp (both)')
valid_filter() { case "$1" in off|fxaa|sharp|fxaa+sharp) return 0 ;; esac; return 1; }

# The labels the menu shows for each picture size: a scale the runtime accepts, from 1
# (the Wii's own) to 4, or a fraction such as 5/2 (gx_draw.c's WII_RECOMP_SCALE).
PICTURE_VALUES=(1 2 5/2 3/1 4)
PICTURE_NAMES=('Wii native (1x)' '2x' '2.5x' '3x (as built)' '4x (default, sharpest)')
ATTACHMENTS=(none nunchuk classic)

picture_name() {
  local i
  for i in "${!PICTURE_VALUES[@]}"; do
    [ "${PICTURE_VALUES[$i]}" = "$1" ] && { printf '%s' "${PICTURE_NAMES[$i]}"; return 0; }
  done
  printf '%s' "$1"
}

load_config() {
  [ -f "$CONFIG" ] || return 0
  local key value
  while IFS='=' read -r key value || [ -n "$key" ]; do
    key=$(trim "${key%%#*}")
    value=$(trim "${value%%#*}")
    case "$key" in
      picture)    valid_picture "$value" && PICTURE=$value ;;
      fullscreen) valid_yes_no "$value" && FULLSCREEN=$value ;;
      sound)      valid_yes_no "$value" && SOUND=$value ;;
      motionplus) valid_yes_no "$value" && MOTIONPLUS=$value ;;
      profile)    valid_profile "$value" && PROFILE=$value ;;
      framelimit) valid_framerate "$value" && FRAMERATE=$value ;;
      filter)     valid_filter "$value" && FILTER=$value ;;
      player1)    valid_attachment "$value" && ATTACH[0]=$value ;;
      player2)    valid_attachment "$value" && ATTACH[1]=$value ;;
      player3)    valid_attachment "$value" && ATTACH[2]=$value ;;
      player4)    valid_attachment "$value" && ATTACH[3]=$value ;;
    esac
  done < "$CONFIG"
}

save_config() {
  local tmp="$CONFIG.tmp" p
  {
    echo "# Wii Sports Resort launcher settings. Delete this file to go back to the defaults."
    echo "# picture is a scale from 1 (the Wii's own) to 4: 1, 2/1 (how this build was made), 5/2, 3/1 or 4."
    echo "picture = $PICTURE"
    echo "fullscreen = $FULLSCREEN"
    echo "sound = $SOUND"
    echo "motionplus = $MOTIONPLUS"
    echo "profile = $PROFILE"
    echo "# framelimit is WII_RECOMP_FPS_LIMIT: 60 (the game's own), 30, or 0 for unlimited."
    echo "framelimit = $FRAMERATE"
    echo "# filter is WII_RECOMP_FILTER: off, fxaa, sharp or fxaa+sharp."
    echo "filter = $FILTER"
    for p in 0 1 2 3; do echo "player$((p + 1)) = ${ATTACH[$p]}"; done
  } > "$tmp" && mv "$tmp" "$CONFIG"
}

# Sets one key in a section of the runtime's controllers.ini. The file the game writes has
# every setting commented out at its default, so a commented line is the one to fill in;
# everything else (key bindings, the other players) is left exactly as it is. The runtime
# names the line and stops on a line it can't read, which is why the value is checked here.
set_key() {  # set_key <file> <section> <key> <value>
  local file=$1 section=$2 key=$3 value=$4 tmp="$1.tmp"
  awk -v bracket="[$section]" -v key="$key" -v value="$value" '
    function trim(text) { gsub(/^[ \t]+|[ \t]+$/, "", text); return text }
    BEGIN { inside = 0; done = 0 }
    {
      if (trim($0) ~ /^\[/) {
        if (inside && !done) { print key " = " value; done = 1 }
        inside = (trim($0) == bracket)
        print
        next
      }
      if (inside && !done && $0 ~ "^[ \t]*#?[ \t]*" key "[ \t]*=") { print key " = " value; done = 1; next }
      print
    }
    END {
      if (inside && !done) { print key " = " value; done = 1 }
      if (!done) { print ""; print bracket; print key " = " value }
    }
  ' "$file" > "$tmp" && mv "$tmp" "$file"
}

apply_controllers() {
  [ -f "$CONTROLLERS" ] || : > "$CONTROLLERS"
  local p
  for p in 0 1 2 3; do
    set_key "$CONTROLLERS" "player$((p + 1))" attachment "${ATTACH[$p]}"
    set_key "$CONTROLLERS" "player$((p + 1))" motionplus "$MOTIONPLUS"
  done
}

pick() {  # pick <title> <option>...: leaves the 1-based choice in REPLY
  local title=$1
  shift
  local options=("$@") number i
  while true; do
    echo
    echo "$title"
    for i in "${!options[@]}"; do printf '  %d) %s\n' $((i + 1)) "${options[$i]}"; done
    printf 'Choose 1-%d: ' "${#options[@]}"
    IFS= read -r number || { echo; return 1; }
    if [[ "$number" =~ ^[0-9]+$ ]] && ((number >= 1 && number <= ${#options[@]})); then
      REPLY=$number
      return 0
    fi
    echo "  That isn't one of the numbers."
  done
}

change_attachment() {  # change_attachment <player index, 0 to 3>
  local index=$1
  pick "Player $((index + 1))'s remote" "${ATTACHMENTS[@]}" && ATTACH[$index]=${ATTACHMENTS[$((REPLY - 1))]}
}

# The save tool (saves.py beside this script): lists, backs up, restores and prepares the
# game's saves. Restoring or starting fresh always backs up the current save first.
saves_tool() {  # saves_tool <args...>
  if [ -f "$PLAY/saves.py" ] && command -v python3 >/dev/null 2>&1; then
    python3 "$PLAY/saves.py" --play "$PLAY" "$@"
  else
    echo "  The save tool (saves.py and python3) isn't in this folder."
    return 1
  fi
}

saves_menu() {
  local answer id
  while true; do
    echo
    echo "Save data (this run starts from: $SAVE_CHOICE)"
    echo " 1) Show the saves and backups"
    echo " 2) Back up the save now"
    echo " 3) Restore a backup now"
    echo " 4) Start from a fresh Wii save (backs up the current save first)"
    echo " 5) Start from a backup (backs up the current save first)"
    echo " 6) Start from the current save"
    echo " b) Back"
    printf 'Choose: '
    IFS= read -r answer || return 0
    case "$answer" in
      1) saves_tool list ;;
      2) saves_tool backup manual ;;
      3) saves_tool list
         printf 'Backup id to restore: '
         IFS= read -r id || continue
         [ -n "$id" ] && saves_tool restore "$id" ;;
      4) SAVE_CHOICE=fresh; echo "  The next Play starts with a fresh Wii save." ;;
      5) saves_tool list
         printf 'Backup id to start from: '
         IFS= read -r id || continue
         [ -n "$id" ] && SAVE_CHOICE="backup:$id" && echo "  The next Play starts from $id." ;;
      6) SAVE_CHOICE=current; echo "  The next Play keeps the current save." ;;
      b|B|'') return 0 ;;
      *) echo "  b to go back, or a number from 1 to 6." ;;
    esac
  done
}

controls_text() {
  cat <<'EOF'
Buttons only — no motion needed

Left hand on WASD is the swing pad:

        +------------------+
        |  W  swing forward |   bowl, throw, shoot, golf downswing
  +-----+------------------+-----+
  | A  swing left    swing right  D |   backhand / forehand (diagonals)
  +-----+------------------+-----+
        |  S  swing back   |   slice, chop, backswing
        +------------------+

  E / Enter / left click     A button — confirm
  Backspace / right click    B button — back
  X (hold while swinging)    soft swing — 45 % power, bowling touch
  1 (hold it)                shake — pedal a bike, paddle a canoe
  F / V                      lean left / right; hold it longer to lean further
  Mouse                      pointer — menus, the sport map, aim
  C / Z                      Nunchuk C / Z (Power Cruising)
  F2 / F3                    next attachment / MotionPlus
  F11 or Alt+Enter           full screen

Controller
  Right face button          A button — confirm, swing right
  Bottom face / ZR           B button — back, swing left
  D-pad                      the same four swings
  Left bumper                soft swing
  Left face / X              1 — shake
  Left / right trigger       lean left / right
  L / ZL                     Nunchuk C / Z (Power Cruising)
  Start / Back               + / -
  Guide / Home               Home
EOF
}

menu() {
  while true; do
    echo
    echo "=================================================="
    echo "  Wii Sports Resort - PC"
    echo "  Press Enter to play.  Controls: mouse + keyboard."
    echo "=================================================="
    echo "  Picture: $(picture_name "$PICTURE")   Full screen: $FULLSCREEN   Sound: $SOUND"
    echo
    echo "  1) Play now"
    echo "  2) Picture quality   $(picture_name "$PICTURE")"
    echo "  3) Full screen       $FULLSCREEN"
    echo "  4) Sound             $SOUND"
    echo "  5) Controls          keys, mouse and controller"
    echo "  6) More settings     remotes, MotionPlus, swing profile, frame rate, saves"
    echo "  q) Quit"
    printf 'Choice (Enter = play): '
    local answer
    IFS= read -r answer || answer=q
    case "$answer" in
      ''|1|p|P) return 0 ;;
      2) pick 'Picture quality' "${PICTURE_NAMES[@]}" && PICTURE=${PICTURE_VALUES[$((REPLY - 1))]} ;;
      3) if [ "$FULLSCREEN" = yes ]; then FULLSCREEN=no; else FULLSCREEN=yes; fi ;;
      4) if [ "$SOUND" = yes ]; then SOUND=no; else SOUND=yes; fi ;;
      5) echo; controls_text; printf 'Press Enter to go back: '; read -r _ || true ;;
      6) more_menu ;;
      q|Q) exit 0 ;;
      *) echo "  Enter to play, q to quit, or a number from 1 to 6." ;;
    esac
  done
}

more_menu() {
  while true; do
    echo
    echo "More settings"
    echo "  1) Player 1's remote  ${ATTACH[0]}"
    echo "  2) Player 2's remote  ${ATTACH[1]}"
    echo "  3) Player 3's remote  ${ATTACH[2]}"
    echo "  4) Player 4's remote  ${ATTACH[3]}"
    echo "  5) Save data          start from: $SAVE_CHOICE"
    echo "  6) MotionPlus         $MOTIONPLUS (every sport in this game needs it)"
    echo "  7) Swing profile      $PROFILE (per-sport button-swing tuning)"
    echo "  8) Frame rate         $FRAMERATE (60 = the game's own, 0 = unlimited)"
    echo "  9) Picture filter     $FILTER"
    echo "  b) Back"
    printf 'Choose: '
    local answer
    IFS= read -r answer || answer=b
    case "$answer" in
      1|2|3|4) change_attachment $((answer - 1)) ;;
      5) saves_menu ;;
      6) if [ "$MOTIONPLUS" = yes ]; then MOTIONPLUS=no; else MOTIONPLUS=yes; fi ;;
      7) pick 'Swing profile' "${PROFILE_NAMES[@]}" && PROFILE=${PROFILES[$((REPLY - 1))]} ;;
      8) pick 'Frame rate' "${FRAMERATE_NAMES[@]}" && FRAMERATE=${FRAMERATES[$((REPLY - 1))]} ;;
      9) pick 'Picture filter' "${FILTER_NAMES[@]}" && FILTER=${FILTERS[$((REPLY - 1))]} ;;
      b|B|'') return 0 ;;
      *) echo "  b to go back, or a number from 1 to 9." ;;
    esac
  done
}

load_config
menu
save_config
apply_controllers

# Restore the chosen backup or start fresh if the menu asked for it; this backs up and
# checks the current save first and stops the launch if that fails.
if [ "$SAVE_CHOICE" != current ]; then
  if [ -f "$PLAY/saves.py" ] && command -v python3 >/dev/null 2>&1; then
    python3 "$PLAY/saves.py" --play "$PLAY" prepare "$SAVE_CHOICE" || { echo "Couldn't prepare the save; not starting."; exit 1; }
  else
    echo "Couldn't prepare the save: saves.py or python3 is missing."; exit 1
  fi
fi

GAME=$(ls "$PLAY"/games/*.wrd 2>/dev/null | head -1 || true)
[ -n "$GAME" ] || { echo "No game image in $PLAY/games: build it first with scripts/setup-linux.sh"; exit 1; }

# The runtime's switches. WII_RECOMP_SCALE picks the picture's size; WII_RECOMP_FULLSCREEN
# any value but 0 starts full screen; WII_RECOMP_MUTE is read as "set at all", so it is
# only exported when the sound is off.
export WII_RECOMP_SCALE="$PICTURE"
[ "$FULLSCREEN" = yes ] && export WII_RECOMP_FULLSCREEN=1
[ "$SOUND" = no ] && export WII_RECOMP_MUTE=1
# The swing profile: the runtime reads it from wsr-swing.ini beside the game (and the
# environment overrides the file), so both are written to match what was picked here.
printf 'profile = %s\n' "$PROFILE" > "$PLAY/wsr-swing.ini"
export WII_RECOMP_SWING_PROFILE="$PROFILE"
# Frame rate: the runtime's WII_RECOMP_FPS_LIMIT. 60 is the game's own timing; 0 runs the
# game loop as fast as the PC draws, and the window title shows the fps as it climbs.
export WII_RECOMP_FPS_LIMIT="$FRAMERATE"
# Picture filter: the runtime's WII_RECOMP_FILTER (off, fxaa, sharp, fxaa+sharp).
export WII_RECOMP_FILTER="$FILTER"
export LD_LIBRARY_PATH="$PLAY/lib:${LD_LIBRARY_PATH:-}"

echo "Starting Wii Sports Resort: $(picture_name "$PICTURE"), fullscreen $FULLSCREEN, sound $SOUND."
exec ./wii-recomp "games/$(basename "$GAME")" "$@"
