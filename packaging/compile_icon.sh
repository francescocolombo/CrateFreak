#!/bin/bash
# Compiles what needs Xcode 26 on a macOS 26 machine: the layered app icon and Freaky's helper.
#   packaging/compile_icon.sh icon
# Every source it reads must be listed in packaging/reuse_icon.sh too.
set -euo pipefail
out=${1:?usage: compile_icon.sh OUTPUT_FOLDER}

sudo xcode-select -s "$(ls -d /Applications/Xcode_26*.app | sort -V | tail -1)"
mkdir -p "$out"
xcrun actool packaging/CrateFreak.icon --compile "$out" --app-icon CrateFreak \
  --enable-on-demand-resources NO --development-region en --target-device mac \
  --platform macosx --minimum-deployment-target 11.0 \
  --output-partial-info-plist "$out/partial.plist"
test -s "$out/Assets.car" && test -s "$out/CrateFreak.icns"
# Freaky's link to Apple's on-device model (used only on macOS 26 and later)
swiftc -parse-as-library -O -target arm64-apple-macos26 packaging/freaky/main.swift -o "$out/freaky"
"$out/freaky" --check || true
