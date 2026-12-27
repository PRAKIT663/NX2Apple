#!/bin/sh
# On a Mac: sh build.sh   (only needed after a change of the source; NxPerf.dylib is ready to use)
cd "$(dirname "$0")" && xcrun -sdk iphoneos clang -target arm64-apple-ios15.0 -O2 -Wall -fvisibility=hidden -ffreestanding -fno-stack-protector -dynamiclib nxperf.c \
  -framework AudioToolbox -Wl,-headerpad,0x400 -install_name @executable_path/Frameworks/NxPerf.dylib -o ../NxPerf.dylib && codesign -f -s - ../NxPerf.dylib
