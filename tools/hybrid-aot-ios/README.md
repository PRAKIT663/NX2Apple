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

## V3

The fixed four-lane integer and floating-point SIMD fixtures lower to ARM
NEON vector operations and compare with independent scalar reference results.
A 64-word guarded memory fixture checks valid writes, rejected invalid indices,
and unchanged sentinel words. On-device Metal submits an original compute
workload and an offscreen perspective triangle, validates output and pixel
readback, and reports GPU command timing, CPU work after GPU submission and
buffer allocation size. Device physical RAM is not the app memory limit.
The small fixtures do not establish real-game compatibility, sustained GPU
throughput, or x86 game FPS.

## V4

After V3 passes, V4 renders original instanced tiles to 640×360 and
1280×720 offscreen color/depth targets. The texture has independently
specified mip levels, including a transparent mip. The pixel readback
verifies explicit mip sampling, depth ordering and alpha discard. Each
profile warms up three frames, measures up to 120 serial frames and reports
mean/p95 CPU-to-completion frame time, offscreen throughput, available GPU
command duration samples, thermal state and logical allocation size.
It stops between frames at serious/critical thermal state or an
eight-second profile budget, reporting incomplete rather than false PASS.
It neither presents frames to the display nor measures game FPS.

## V4.1

Separates a one-frame 64×64 correctness check from the full two-resolution
benchmark. At Serious, skips CPU/compute benchmarks and full profiles,
permitting only the tiny correctness fixture (three quads and readback).
At Critical, no new scene work is submitted. Full profiles still stop for
Serious or Critical. A successful quick check is shown separately and
does not claim that the full benchmark passed. The UI follows the iOS
thermal-state notification.

## V5

A new original 42-byte x86-64 function was assembled from fixture_x86.S
and executed on an x86-64 host against a separately written C oracle.
The 10,049 cases produce the digest 36b5a91180562492. The build-time
translator accepts only those exact bytes and resolves the three branch
destinations from their encoded displacements. The ARM64 build validates
the same cases and digest on macOS and in a separate iOS test. All native
code is compiled before installation. There is no PE loader, JIT,
general x86 decoder, Windows compatibility layer, or game content.
The V4.1 graphics tests remain available separately.

## V6

A fixture-specific optimization of V5 hoists the multiplier, fuses integer
multiply/add and replaces the two-way branch with conditional select.
A second original 55-byte x86 fixture has a local call/return and three
bounded stack words. The build-time translator accepts exactly that
fixture and maps its local stack and return to an aligned ARM64 frame.
Both are independently checked on 10,049 cases with native x86 digests
36b5a91180562492 and 824baa8dea35e1fc. The app reports medians over five
rotating-order timing rounds, with thermal gating. No arbitrary executable
loading or general instruction translation is implemented.

## V7

An original 61-byte x86-32 cdecl fixture has four 32-bit integer lanes,
lane rotation/XOR, and two double-precision SSE2 lanes. Its three buffers
are fixed 32-byte objects. The ELF32 binary was assembled and checked in
32-bit CPU emulation because the Linux host cannot execute ELF32 directly.
An independent scalar oracle compares FP64 bits and verifies input data
and surrounding guard words. The digest for 10,049 cases is 03b898b6,
also matched in ARM64 emulation. CI runs the generated native ARM64
fixture on Mac, and the iOS app provides a separate V7 test.
This is not general SSE2 translation or Windows executable loading.

## V8

A new original interactive Metal scene loads a separate bundled JSON mesh.
The asset loader limits file size, vertex/index counts, floating-point
ranges, unit normals and indices before allocating GPU buffers. The
Apple Silicon CI test validates the original mesh and five rejection
cases. The scene uses a precompiled V6 CPU function and compares it to
the reference per frame. It presents a shaded rotating cube with depth,
rotation, tilt, zoom and 30/60 FPS target controls. Completed command
throughput, CPU encoding time and GPU command duration are shown.
Only one command is in flight, and rendering stops when paused, leaving
the scene, backgrounded, or at Serious/Critical thermal state.
The file contains original geometry only. No game files or executable
loading. V4.1–V7 tests remain separately available.
