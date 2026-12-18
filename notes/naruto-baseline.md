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

## What to back up
1. **Repo**: `build.yml` on main at `44acc16` and this file. Create a GitHub Release named `naruto-baseline`
   from `44acc16` so main edits cannot overwrite it. Leave `build-naruto-storm4.yml` untouched.
2. **Built files from run 49846683381** (artifacts expire after 7 days, so download them):
   `Naruto-V2-Verified-IPA`, and `Naruto-V2-Verified-Game-Data` (`romfs.img`, about 13 GB).
3. **Logs that prove it works**: the device `log.txt` with correct characters (compare `boot: env ...` and
   `no BC: ...` lines on other games) and `V2-Diagnostics.zip` of the same run.
4. **A short video** of character select and a fight with normal characters.
5. **Outside the repo**: the artifact password (secret `ARTIFACT_PASSWORD`) and the `DLC_URL` secret.
   A new repo needs both set again in Settings, Secrets.

Not worth keeping: CapturedGL (the same 387 files every run), V2-Build-Logs, and the IPA or logs from runs
where the characters were still black.

## Story-mode battle crash (update 1.3.0)

The first story battle crashed at the same place in three device logs: `CRASH sig=11 pc=sdk+0x50ac50 lr=main+0xf7fd20`, with and without a romfs overlay. The code (read with the `analyze-naruto-crash` workflow, ExeFS of base + update 1.3.0, build ID D3016FC0C0402DFB70FBA6B826EA772F705BE02F) is `strlen(NULL)` in the function at `main+0xf7fce0`: an item whose text pointers at +0x18 and +0x20 are both null (confirmed from the object words in both crash dumps). Input `story_fix` (default on) makes the `cbz x0` at `main+0xf7fd0c` branch to the function's epilogue (`B4000080` -> `B40004A0`) through a pchtxt ExeFS patch (`DM_EXEFS_PATCHES`). Why the item has no text on iOS is not known.

## Touch button arrangement (`touch_layout`)
`build.yml` input `touch_layout` (builtin, fighter, high, wide) adds `DM_TOUCH_LAYOUT=1;2d/...;3d/...` to the app's `dm/env.txt`
(same value the in-app touch editor writes: steps of a quarter face key, x right, y down). The engine puts a control back in its
built-in place when a move does not fit, so a preset cannot break the pad. Not yet checked on a device: fine-tune in the app's editor.
Button artwork is separate (Documents/custom_buttons, see tools/naruto/files_skin.py).
