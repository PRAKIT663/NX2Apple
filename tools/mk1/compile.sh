#!/bin/bash
# compile.sh <engine>: compiles the app files the Mortal Kombat 1 patches touch, for the iPhone, without building an app. Needs Xcode; no game file.
# The host's constants come from a profile the engine already has: only their names matter here. Every file is tried, so one run shows all the errors.
set -uo pipefail
cd "$1" || exit 1
sdk="$(xcrun --sdk iphoneos --show-sdk-path)" || exit 1
target=arm64-apple-ios26.0; gen="$(mktemp -d)"; failed=0
profile="$(grep -l '^fps_target' dm/games/0*/game.tsv | head -1)"; [[ -n "$profile" ]] || { echo "::error::No profile with fps_target in the engine."; exit 1; }
python3 dm/games/game.py header "$(basename "$(dirname "$profile")")" "$gen/game_profile.h" || exit 1
inc=(-I"$gen" -Idm/ios/Sources -Idm/host)
try() { echo "$1"; shift; "$@" || failed=1; }
for f in main.m front_ios.m DmGamepad.m; do
  try "$f" xcrun --sdk iphoneos clang -target "$target" -isysroot "$sdk" -mcpu=apple-m1 -w -ferror-limit=0 -fobjc-arc -fmodules -fsyntax-only "${inc[@]}" "dm/ios/Sources/$f"
done
for f in hle_misc.c hle_fs.c hle_uemalloc.c; do
  try "$f" xcrun --sdk iphoneos clang -target "$target" -isysroot "$sdk" -mcpu=apple-m1 -w -ferror-limit=0 -std=gnu11 -fsyntax-only "${inc[@]}" "dm/host/$f"
done
try Swift xcrun --sdk iphoneos swiftc -sdk "$sdk" -target "$target" -swift-version 5 -typecheck -parse-as-library \
  -import-objc-header dm/ios/Sources/DmIOS-Bridging-Header.h -Xcc -I"$gen" -Xcc -Idm/ios/Sources -Xcc -Idm/host dm/ios/Sources/*.swift
if (( failed )); then echo "::error::The changed app code does not compile."; exit 1; fi
echo "The changed app code compiles for the iPhone."
