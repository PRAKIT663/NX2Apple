# Baseline: Naruto Storm 4 Road to Boruto on iPhone 13+ (tested working)

Verified on iPhone 15 (non-Pro, ~5.7 GB RAM) on 2026-12-17 with `build.yml` at commit `44acc16`
(run 49846683381): characters render normally, 30 fps stable, DLC inside the IPA.
Use this file as the starting checklist when porting another game.

## Run inputs that worked
| input | value |
|---|---|
| device | iPhone 13 - 15 / 15 Plus (BC fallback) |
| resolution | 540 |
| low_memory_mode | on |
| textures | bc1 (DM_NO_BC_ASTC=bc1) |
| ui_source | mac |
| shader_capture | on |
| gl_bc_fix | on |
| mip_fix | on |
| bc_keylog | off |
| bc_cpu | off (no effect since patch 0081) |
| fps_cap | 30 |
| show_fps | on |
| include_dlc | on |

Do not leave a `Documents/env.txt` on the device: it overrides the values baked in the IPA.

## The fixes, in the order they were found
1. **GL BC fix** (`gl_bc_fix`, patch_gl_bc.py): decode BC1-3 in the GL menu layer on GPUs without BC formats.
   Without it the game crashes with `MTLTextureDescriptor invalid pixelFormat 134`.
2. **mip fix** (`mip_fix`): in `dm/gfx/nvn/nvn_mtl.m`, `tex_mip_prefix()` accepted only block-compressed formats
   (`!fmt_compressed`). Storm 4 uploads each character colour map into a two-level BGR565 512x512 texture and
   samples it through a one-level texture at the same pool offset, so the short texture read an empty Metal
   texture and all 3D characters drew black. The step replaces the check with `fmt_depth(...)`, the same
   one-line change as upstream seedds/nxnative (docs/reference/rendering.md, "A shorter mip chain lost the
   uploaded levels"). The step fails loudly if the line is not found and is idempotent.
3. **30 fps cap**: the game logic runs at the cap, 30 gave steady frame pacing (33 ms) and thermal state 2.
4. **DLC stays inside the IPA** (`aoc/`), game data only `romfs.img`.

## What did NOT help (do not retry first)
- `DM_NO_BC_ASTC` = all / bc1 / 0 (rgba): no change to the black characters.
- `DM_PROF_TEX_BC_CPU=1`: no effect, patch 0081 removed the profile switch.
- Re-capturing GL shaders: the capture is the same 387 files every time.

## Checklist for the next game
1. Read the game's page in the upstream engine docs (`dm/games/<id>/README.md`, `docs/reference/rendering.md`):
   known bugs are often already written down.
2. Compare the engine commit that `build.yml` checks out with upstream head before debugging.
3. Run with textures=bc1, fps_cap 30 first; check the log head (`boot: env ...`, `no BC: ...`).
4. If an effect is missing (black, static), grep the log for `[RED]` skipped copies and `same-pass feedback`.
