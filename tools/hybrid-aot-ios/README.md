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

## V2

V2 adds a fixed one-to-eight iteration loop, carry-dependent branches,
eight initialized scratch words, ABI-preserved registers around a compiled
fallback call, the six ADD/SUB status flags (CF, ZF, SF, OF, AF, PF), and a
double-precision multiply/add fixture. The independent native C reference
checks every result with edge and pseudorandom inputs. This is still a
fixed synthetic demonstration, not a general x86 translator. It does not
implement arbitrary guest memory, x87/SSE, Windows DLLs or executable loading.
