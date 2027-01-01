#!/usr/bin/env bash
# Publishes the built play/ folder to the rolling "latest" GitHub release.
# Archives over GitHub's 2 GiB asset limit are split into parts.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HERE"
ID=$(python3 -c 'import json; print(json.load(open("game.json"))["id"])')
[ -x play/wii-recomp ] || { echo "no play/ build to publish"; exit 1; }

TAG=latest
NAME="wii-sports-resort-pc-linux.tar.zst"
LIMIT_MB=1900

mkdir -p dist
rm -f dist/*
tar --zstd -cf "dist/$NAME" -C play .
SIZE_MB=$(( $(stat -c %s "dist/$NAME") / 1024 / 1024 ))
echo "Archive size: ${SIZE_MB} MiB"

if [ "$SIZE_MB" -gt "$LIMIT_MB" ]; then
  split -b 1800M -d --suffix-length=2 "dist/$NAME" "dist/${NAME}.part-"
  rm "dist/$NAME"
fi
ls -lh dist/

ensure_release() {
  gh release view "$TAG" >/dev/null 2>&1 || \
    gh release create "$TAG" --title "Latest build" \
      --notes "Rolling native port builds made in CI from the USA disc ($ID). The archives contain the game's data, prepared for your own use. Linux: unpack the tar.zst (cat parts first), run play.sh. Windows: unzip (start with the .001 part if split), run play\\Launch.bat."
}

ensure_release
# Two workflow runs can finish together and upload to the same release at once; GitHub
# answers the second one's in-flight upload with a 404. Try again, making sure the release
# is still there first.
uploaded=0
for attempt in 1 2 3 4 5; do
  if gh release upload "$TAG" dist/* --clobber; then uploaded=1; break; fi
  sleep 10
  ensure_release
done
[ "$uploaded" = 1 ] || { echo "Could not upload to the '$TAG' release after 5 tries."; exit 1; }
echo "Published to the '$TAG' release."
