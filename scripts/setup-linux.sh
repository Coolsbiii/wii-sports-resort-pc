#!/usr/bin/env bash
# Builds the native Linux build of Wii Sports Resort from a Wii disc image.
#
#   scripts/setup-linux.sh                # downloads the USA disc named in game.json, checks its SHA-1
#   scripts/setup-linux.sh /path/to.iso   # uses your own .iso / .rvz / .wbfs disc image
#
# Output: play/ — wii-recomp, games/RZTE01.wrd (the game as native code), play/play.sh
# Everything it builds lives under build/, play/ and disc/ (all git-ignored).
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HERE"

field() { python3 -c 'import json,sys; g=json.load(open("game.json")); print(eval("g" + sys.argv[1]))' "$1"; }
ID=$(field "['id']")
RUNTIME_REPO=$(field "['runtime']['repository']")
RUNTIME_COMMIT=$(field "['runtime']['commit']")
DISC_URL=$(field "['disc']['source']")
DISC_SHA1=$(field "['disc']['sha1']")
TITLE_FOLDER=$(field ".get('title_folder', '')")
BREAKPOINTS=$(field "['fifo_breakpoints']")
SCALE=$(field ".get('scale', '')")

DISC=${1:---fetch}

# 1. Build packages (Debian/Ubuntu names; on other distros install the same libraries).
PACKAGES="clang ninja-build cmake pkg-config python3 curl git p7zip-full
  libglfw3-dev libvulkan-dev libshaderc-dev libasound2-dev
  libudev-dev libusb-1.0-0-dev libx11-dev libxext-dev libxrandr-dev
  libxcursor-dev libxi-dev libxss-dev libxtst-dev libxkbcommon-dev
  libwayland-dev libdbus-1-dev"
if command -v apt-get >/dev/null 2>&1; then
  MISSING=$(for p in $PACKAGES; do dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || echo "$p"; done)
  if [ -n "$MISSING" ]; then
    echo "Installing missing packages:" $MISSING
    SUDO=""; [ "$(id -u)" = 0 ] || SUDO=sudo
    $SUDO apt-get update -qq
    $SUDO apt-get install -y -qq $MISSING
  fi
fi

# 2. The disc: fetch the one in game.json or take the given file.
if [ "$DISC" = "--fetch" ]; then
  mkdir -p "$HERE/disc"
  ARCHIVE="$HERE/disc/$ID.archive"
  if [ ! -f "$ARCHIVE" ] || ! echo "$DISC_SHA1  $ARCHIVE" | sha1sum -c - >/dev/null 2>&1; then
    echo "Downloading the disc image from $DISC_URL"
    # Resume across attempts. An attempt ends after 20 min or when the speed drops below
    # 200 KB/s for 30 s (a crawling connection that would otherwise run for hours).
    for attempt in 1 2 3 4 5 6 7 8; do
      curl -fL -C - --max-time 1200 --speed-limit 200000 --speed-time 30 -o "$ARCHIVE" "$DISC_URL" && break
      echo "Download attempt $attempt failed, retrying in 10 s..."
      sleep 10
    done
    echo "$DISC_SHA1  $ARCHIVE" | sha1sum -c -
  else
    echo "Disc archive already here and its SHA-1 checks out."
  fi
  case "$DISC_URL" in
    *.zip|*.ZIP)
      echo "Unpacking the disc archive..."
      RAW="$HERE/disc/raw"
      rm -rf "$RAW"; mkdir -p "$RAW"
      unzip -q -o "$ARCHIVE" -d "$RAW"
      DISC=$(find "$RAW" -type f \( -iname '*.iso' -o -iname '*.rvz' -o -iname '*.wbfs' -o -iname '*.gcz' -o -iname '*.wia' \) | head -1 || true)
      ;;
    *.7z|*.7Z)
      # The archive.org copy of the USA disc is a 7z holding one WBFS image.
      echo "Unpacking the 7z disc archive..."
      RAW="$HERE/disc/raw"
      rm -rf "$RAW"; mkdir -p "$RAW"
      SEVENZ=$(command -v 7z || command -v 7za || command -v 7zr || true)
      [ -n "$SEVENZ" ] || { echo "7z is needed to unpack $ARCHIVE (apt install p7zip-full)"; exit 1; }
      "$SEVENZ" x -y -o"$RAW" "$ARCHIVE" >/dev/null
      DISC=$(find "$RAW" -type f \( -iname '*.iso' -o -iname '*.rvz' -o -iname '*.wbfs' -o -iname '*.gcz' -o -iname '*.wia' \) | head -1 || true)
      ;;
    *)
      DISC="$ARCHIVE"
      ;;
  esac
  [ -n "$DISC" ] || { echo "No disc image inside $ARCHIVE"; exit 1; }
fi
[ -f "$DISC" ] || { echo "Can't find the disc image $DISC"; exit 1; }

# 3. The runtime (the Wii console rebuilt as native software), at the tested commit.
RUNTIME="$HERE/build/runtime"
if [ ! -d "$RUNTIME/.git" ]; then
  git clone --quiet "$RUNTIME_REPO" "$RUNTIME"
fi
git -C "$RUNTIME" fetch --quiet origin
git -C "$RUNTIME" checkout --quiet "$RUNTIME_COMMIT"
# Apply the 2 GB .wrd fix the pinned runtime predates (no-op on Linux, needed for the
# Windows build; see scripts/patch-runtime.py).
python3 "$HERE/scripts/patch-runtime.py" "$RUNTIME"
# HD texture loader and button swings: extra runtime sources; build_file.py compiles every runtime/*.c.
cp "$HERE/runtime-extra/hd_textures.c" "$HERE/runtime-extra/hd_textures.h" "$HERE/runtime-extra/stb_image.h" "$RUNTIME/recomp/runtime/"
cp "$HERE/runtime-extra/wsr_swing.c" "$HERE/runtime-extra/wsr_swing.h" "$RUNTIME/recomp/runtime/"

# SDL3 (controllers) from source, into ~/.local unless the system has it.
export SDL3_PREFIX=${SDL3_PREFIX:-$HOME/.local}
if ! pkg-config --exists sdl3 2>/dev/null && ! ls "$SDL3_PREFIX"/lib*/libSDL3.so* >/dev/null 2>&1; then
  "$RUNTIME/recomp/tools/sdl3_setup.sh" --prefix "$SDL3_PREFIX"
fi

# 4. Extract the disc to a folder, translate the disc's PowerPC code to C, compile it
#    and pack it as one .wrd image.
if [ -n "$TITLE_FOLDER" ] && [ -f "$HERE/profile.txt" ] && [ ! -f "$RUNTIME/recomp/build/title-data/$TITLE_FOLDER/profile.txt" ]; then
  mkdir -p "$RUNTIME/recomp/build/title-data/$TITLE_FOLDER"
  cp "$HERE/profile.txt" "$RUNTIME/recomp/build/title-data/$TITLE_FOLDER/"
fi
DISC_DIR="$HERE/build/disc"
python3 "$RUNTIME/recomp/tools/extract_disc.py" "$DISC" --into "$DISC_DIR" --force
rm -rf "$HERE/disc/raw"
ARGS=("$DISC_DIR")
[ "$BREAKPOINTS" = "True" ] && ARGS+=(--fifo-breakpoints)
[ -n "$SCALE" ] && ARGS+=(--scale "$SCALE")
python3 "$RUNTIME/recomp/tools/add_game.py" "${ARGS[@]}"

GOT=$(head -c 6 "$DISC_DIR"/sys/boot.bin 2>/dev/null | head -c 6 || true)
[ -n "$GOT" ] && [ "$GOT" != "$ID" ] && echo "Note: your disc is $GOT; this port is configured for $ID. It may still work."

# 5. A folder you can play from.
PLAY="$HERE/play"
rm -rf "$PLAY"
mkdir -p "$PLAY/games" "$PLAY/lib"
cp "$RUNTIME/recomp/build/wii-recomp" "$PLAY/"
cp "$RUNTIME/games/$ID.wrd" "$PLAY/games/"
# Bundle the few libraries the distro might not have; everything else is the system's.
if command -v ldd >/dev/null 2>&1; then
  ldd "$PLAY/wii-recomp" | awk '/=>/ {print $3}' | while read -r lib; do
    case "$(basename "$lib")" in
      libSDL3*|libglfw*|libshaderc*) cp -L "$lib" "$PLAY/lib/" 2>/dev/null || true ;;
    esac
  done
fi
if ls "$SDL3_PREFIX"/lib*/libSDL3.so* >/dev/null 2>&1 && [ ! -e "$PLAY/lib/libSDL3.so.0" ]; then
  cp -L "$SDL3_PREFIX"/lib*/libSDL3.so* "$PLAY/lib/" 2>/dev/null || true
fi
cp "$HERE/scripts/launcher/launch.sh" "$PLAY/launch.sh"
cp "$HERE/scripts/controllers.ini" "$PLAY/controllers.ini"
cp "$HERE/scripts/saves.py" "$PLAY/saves.py"
cp "$HERE/scripts/Saves.ps1" "$PLAY/Saves.ps1"
cp "$HERE/scripts/saves-cli.ps1" "$PLAY/saves-cli.ps1"
mkdir -p "$PLAY/mods/textures"
cp "$HERE/runtime-extra/HD-TEXTURES.md" "$PLAY/HD-TEXTURES.txt"
cat > "$PLAY/play.sh" <<EOF
#!/usr/bin/env bash
cd "\$(dirname "\$0")"
export LD_LIBRARY_PATH="\$PWD/lib:\${LD_LIBRARY_PATH:-}"
exec ./wii-recomp "games/$ID.wrd" "\$@"
EOF
chmod +x "$PLAY/play.sh" "$PLAY/launch.sh" "$PLAY/wii-recomp"

echo
echo "Done. Play with: $PLAY/play.sh (straight in) or $PLAY/launch.sh (menu - Enter plays)."
echo "The launcher keeps picture quality, full screen, sound, each remote's attachment and the saves."
echo "Controls are written to play/controllers.ini on the first start (Enter = A, mouse = pointer)."
