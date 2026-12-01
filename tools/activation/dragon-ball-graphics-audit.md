# iOS fallback graphics audit

Scope: pinned renderer `mianmuhammadse/nxnative-nobc@634829096267587aed7a578cdcc2ea72ed77ecd8`, on devices lacking native BC. The reported symptom is missing/dark terrain and grass on A14/A16, with the same older app rendering correctly on A18 Pro. This is evidence for testing the fallback path, not proof that every missing pixel has the same cause.

## Changes

- Keep original BC blocks in guest storage after buffer uploads, including ASTC-transcoded and unpacked uploads. Never write unpacked/ASTC bytes into BC storage.
- Decode a single supported 2D slice of BC1–5 in GPU replay order, behind earlier writes and inline updates. Existing upload-batch decoding uses origin (0,0), replay decoding takes the validated mip and region origin. The GPU ASTC path keeps the original compressed representation where appropriate.
- For raw integer texture aliases of BC1–5, propagate explicit copied regions to the compressed peer in GPU order, including nonzero mip levels and partial edge blocks. The native alias path stays unchanged. Reverse copies are not attempted from a lossy host representation.
- Keep RGB DXT1 opaque in CPU and GPU decompression, while RGBA DXT1 retains its punch-through alpha. Preserve the existing ASTC transcoder and format swizzles.
- Reject undersized CPU decode strides and use aligned temporary blocks for unaligned source/destination addresses. BC6H retains the existing RGBA16F representation and BC7 retains its linear/sRGB format mapping.
- Cap extra GPU staging per operation and limit new diagnostic output. Keep the existing FPS, resolution, graphics settings, shader data identity and shader translation unchanged.

- Preserve exact small CPU-decoded BC6H/BC7 mip payloads in a bounded, immutable per-host-texture cache, invalidated on a GPU write or upload reuse. Exact full-mip copies reuse the original blocks for guest storage; transformed or unknown copies do not. The cache is bounded to 16 MiB including a per-entry overhead allowance.
- Guard the slim signing archive at 256 MiB compressed and 512 MiB unpacked; ROM and shader data stay external and identity-matched. These caps do not include iOS's temporary installation storage or the separately installed data.

## Tests and limitations

The preflight tests use synthetic blocks, not game data. They exercise signed BC4/5, BC6H/BC7 format mapping and edge mips, RGB/RGBA BC1 alpha, strides, GPU replay region bounds and source-order contracts. The Xcode runner checks the new replay routines against the iOS Metal SDK and compiles the decoder shader if the offline Metal compiler is present.

These changes do not implement a GPU BC6H/BC7 decoder, reverse alias synchronization, arbitrary image-store dirty-region tracking, or lossless reconstruction of original compressed blocks from an arbitrary decoded texture-to-texture copy. The new exact-mip path is intentionally limited to proven 2D whole-level copies of retained original blocks; missed or evicted provenance still logs a miss. Multi-slice/3D uploads keep their existing fallback. The shader translator, texture eviction and frame scheduler have not been shown to be defective by the available logs. Do not change them speculatively. The present-resolution control does not alter internal rendering resolution; an internal scale needs an explicitly supported renderer hook.

## Device verification

Use the same scene, resolution, graphics preset, camera and IPA/code revision on each device. Compare the terrain first on A14 and A16, then ensure A18 Pro still uses its working native path. Check near/far mip transitions, grass/leaf alpha, texture normal maps, and HDR lighting. Test repeated scene transitions to detect stale textures or memory growth. Record median FPS, frame-time spikes and memory before/after rather than judging from a single screenshot. Capture the bounded `[dbz-terrain]` GPU replay/alias/writeback messages and remaining writeback misses. Use `DM_NVN_BC_ALIAS=0` only as a controlled developer A/B comparison. No hardware result is implied by a green preflight.

## Performance controls

- Prepare known shaders and pipelines before frame one (the existing engine prewarm path), with automatic concurrency limited to two jobs on no-BC iPhones. Optional persistent Metal 4 pipeline archives and whole-set prebuilding remain separate opt-in features, since they can increase memory use. The frame-rate preset no longer silently resets the user's archive or console-mode selection.
- Allow the adaptive hold logic to cap intentional waits at two 60-Hz vsyncs (30 Hz), without forcing the game to claim that it actually renders at 30 FPS. The original limit can be selected, and hold-off remains available. The 120 Hz timing-base conversion and existing rules for 30, 40, and 120 FPS are preserved.
- The independent internal render scale requires an actual `RENDER_SCALE` fixup. This pinned profile has not demonstrated one, so its UI explains the distinction; handheld/docked mode remains the supported game-controlled internal resolution choice. Do not advertise a fake internal-resolution slider or scale arbitrary Metal targets.
- Compare cold/warm launch times, memory and 30/60 FPS p95 on a physical A16 device. No new archive or prewarm asset is embedded in the slim installer.

## Texture quality and cache controls

- Optional surface LOD bias (0, +0.5, +1) and anisotropy ceiling (unchanged, 2x, 4x, 8x) alter ordinary repeating trilinear samplers only. Preserve comparison/reduction samplers, clamped or border addressing, non-mipmapped sampling, and explicit game LOD biases. Defaults preserve the original sampling.
- Idle texture-cache policy (automatic/periodic/memory-pressure only) and 15/30/60-second idle threshold expose the existing safe eviction path. The exclusions for GPU-written, sparse, pinned, placed, and shared textures remain intact. Shorter thresholds may cause more reloads; they do not shrink live textures.
- The later engine's static top-mip skipping feature is not directly compatible with this pinned fallback renderer, whose compressed aliases and writeback are already under repair. Do not cut mip allocations or advertise texture-RAM savings from sampler bias. Shadow quality, AA, effects quality, and game-driven dynamic resolution have no verified control hook in this profile. Do not alter shader semantics or game assets speculatively.

## Monitoring, thermal protection and local profiles

- The optional compact HUD reports actual presented FPS, the average interval derived from that FPS, a recently completed GPU frame's existing timing-ring data (no GPU wait), process physical footprint, process memory headroom, and iOS thermal state. Missing data is shown as unavailable. The existing Apple Metal HUD remains separately available.
- Thermal guard caps only the presentation drawable's short edge at 720p for Serious and 540p for Critical. It never raises a lower user cap, leaves the internal renderer and frame-rate target unchanged, and restores the selected presentation scale after 30 seconds below Serious. It is not an internal dynamic-resolution implementation.
- The existing frame-buffering and prewarming controls remain available. Two local graphics profile slots save only allowlisted settings and validate every value against the current launcher before restoring; fixed environment overrides, game saves and activation data are untouched.
- No top-mip allocation skipping is enabled on this pinned fallback renderer: copy-path, alias and writeback correctness have priority over speculative memory reductions. Device testing is still required for thermal behavior, input latency, rendering correctness and UI placement.
