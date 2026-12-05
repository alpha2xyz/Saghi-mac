#!/usr/bin/env bash
# Builds saghi-capture with swiftc (no Xcode project). Output: ./saghi-capture
set -euo pipefail
cd "$(dirname "$0")"
swiftc -O -target arm64-apple-macos14.4 main.swift -o saghi-capture \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist
# Ad-hoc sign with a fixed identifier so macOS permissions have a stable name.
codesign --force --sign "${SAGHI_SIGN_IDENTITY:--}" --identifier app.saghi.capture saghi-capture
echo "built $(pwd)/saghi-capture"
