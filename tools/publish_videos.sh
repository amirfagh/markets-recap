#!/usr/bin/env bash
# Publish one day's videos to the "daily-videos" branch (en/ ar/ he/ folders + DATE.txt).
# The branch is a single commit, force-replaced every day, so the repo does not grow with
# old videos. The Windows downloader (tools/windows/get-videos.ps1) pulls this branch.
# Usage: tools/publish_videos.sh 2026-11-30
set -euo pipefail
DATE="${1:?date YYYY-MM-DD}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/out/$DATE"
[ -d "$SRC" ] || { echo "no $SRC"; exit 1; }
URL="$(git -C "$ROOT" remote get-url origin)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
for lang in en ar he; do
  mkdir -p "$STAGE/$lang"
  cp "$SRC/$lang"/* "$STAGE/$lang/"
done
echo "$DATE" > "$STAGE/DATE.txt"
git -C "$STAGE" init -q -b daily-videos
git -C "$STAGE" -c user.name="amirfagh" -c user.email="amirfagh@users.noreply.github.com" \
  add -A
git -C "$STAGE" -c user.name="amirfagh" -c user.email="amirfagh@users.noreply.github.com" \
  commit -q -m "videos: $DATE"
for i in 1 2 3 4; do
  git -C "$STAGE" push -q --force "$URL" daily-videos:daily-videos && break
  sleep $((2 ** i))
done
echo "published daily-videos for $DATE ($(find "$STAGE" -type f -not -path '*/.git/*' | wc -l) files, $(du -sh --exclude=.git "$STAGE" | cut -f1))"
