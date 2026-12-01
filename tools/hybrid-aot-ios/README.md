# Hybrid AOT iOS synthetic demo

An independently generated ARM64 arithmetic routine executes a fixed original
program. It uses eight bounded scratch words, one local function and a
precompiled fallback rotate function. A separate C expression validates its
results. Neither path loads x86 executables, Windows APIs, game data or JIT code.

The workflow tests the assembled ARM64 routine on a Mac and links it into
an unsigned iOS 26+ diagnostic app. On an iPhone the app validates another
10,000 inputs and reports timings for two native ARM64 paths. These times
do not predict emulated Windows game performance. Normal Apple signing is
required for device installation.
