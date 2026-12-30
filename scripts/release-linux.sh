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

gh release view "$TAG" >/dev/null 2>&1 || \
  gh release create "$TAG" --title "Latest build" \
    --notes "Rolling native port builds made in CI from the USA disc ($ID). The archives contain the game's data, prepared for your own use. Linux: unpack the tar.zst (cat parts first), run play.sh. Windows: unzip (start with the .001 part if split), run play\\Launch.bat."
gh release upload "$TAG" dist/* --clobber
echo "Published to the '$TAG' release."
