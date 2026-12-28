#!/bin/bash
# compile.sh <engine>: compiles the app files the Mortal Kombat 1 patches touch, for the iPhone, without building an app. Needs Xcode; no game file.
set -euo pipefail
cd "$1"
sdk="$(xcrun --sdk iphoneos --show-sdk-path)"; target=arm64-apple-ios26.0
inc=(-Idm/host/tests/memory_profile -Idm/ios/Sources -Idm/host)
for f in main.m front_ios.m DmGamepad.m; do
  echo "$f"; xcrun --sdk iphoneos clang -target "$target" -isysroot "$sdk" -fobjc-arc -fmodules -fsyntax-only "${inc[@]}" "dm/ios/Sources/$f"
done
for f in hle_misc.c hle_fs.c; do
  echo "$f"; xcrun --sdk iphoneos clang -target "$target" -isysroot "$sdk" -std=gnu11 -fsyntax-only "${inc[@]}" "dm/host/$f"
done
echo "Swift"; xcrun --sdk iphoneos swiftc -sdk "$sdk" -target "$target" -swift-version 5 -typecheck -parse-as-library \
  -import-objc-header dm/ios/Sources/DmIOS-Bridging-Header.h -Xcc -Idm/host/tests/memory_profile -Xcc -Idm/ios/Sources -Xcc -Idm/host dm/ios/Sources/*.swift
echo "The changed app code compiles for the iPhone."
