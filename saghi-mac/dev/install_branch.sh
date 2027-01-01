#!/usr/bin/env bash
# Install a LOCAL commit into the installed Saghi.app, with one step back.
#
#   dev/install_branch.sh <commit-or-branch>   install (only after the owner said yes)
#   dev/install_branch.sh --undo               put the saved version back
#
# install_local.sh stays the normal way (origin/main only). This one is for a
# trial the owner approved before the merge. The version it replaces is saved
# in the data dir and is never overwritten by a second trial.
set -euo pipefail

APP="${SAGHI_APP:-$HOME/Applications/Saghi.app}"
PKG="$APP/Contents/Resources/app/saghi"
SAVED="$HOME/Library/Application Support/Saghi/before-trial"
[ -d "$PKG" ] || { echo "Saghi.app not found at $APP" >&2; exit 1; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ "${1:-}" = "--undo" ]; then
  [ -d "$SAVED/saghi" ] || { echo "No saved version in $SAVED" >&2; exit 1; }
  NEW="$SAVED/saghi"
else
  REPO="$(cd "$(dirname "$0")/../.." && pwd)"
  SHA="$(git -C "$REPO" rev-parse --short "${1:?commit or branch, or --undo}^{commit}")"
  git -C "$REPO" archive "$SHA" saghi-mac/saghi saghi-mac/dev/install_branch.sh | tar -x -C "$TMP"
  NEW="$TMP/saghi-mac/saghi"
  if [ ! -d "$SAVED/saghi" ]; then
    mkdir -p "$SAVED.tmp"
    cp -R "$PKG" "$SAVED.tmp/saghi"
    mv "$SAVED.tmp" "$SAVED"
  fi
  cp "$TMP/saghi-mac/dev/install_branch.sh" "$SAVED/install_branch.sh"
  # Same number as the saved version plus .1: above it, below the next release.
  BASE="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SAVED/saghi/_version.py")"
  sed -e "s/^# .*/# Trial of local commit $SHA, written by saghi-mac\/dev\/install_branch.sh -- do not edit./" \
      -e "s/^__version__ = .*/__version__ = \"$BASE.1\"/" "$SAVED/saghi/_version.py" > "$NEW/_version.py"
fi
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$NEW/_version.py")"

pkill -f "$APP/Contents/MacOS/Saghi" || true
sleep 2
rsync -a --delete "$NEW/" "$PKG/"
PY="$APP/Contents/Resources/venv/bin/python3.12"
# Compile before signing, so running the app does not change signed files.
"$PY" -m compileall -q -f "$PKG" >/dev/null
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" -c "Set :CFBundleVersion $VERSION" "$APP/Contents/Info.plist"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$APP/Contents/Resources/app" "$PY" -m saghi.bundle_sign "$APP"
open "$APP"
echo "Saghi is now version $VERSION"
