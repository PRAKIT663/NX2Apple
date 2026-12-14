# Generic iOS runtime controls and performance kit

The two experimental workflows `Generic iOS Performance and Controls Kit`
(branch `experiment/ios-performance-controls-kit`) and
`Generic Custom Controls and Offline License`
(branch `experiment/ios-custom-controls-offline`, commit
`847bf21ee73addee7622a1c48de6cd9db389c957`) supplied original art,
presentation and camera policies, a standalone controls demo, and source
adapters for a different pinned generic renderer. The latter demo was not a
production game renderer.

This fork carries only the original generic artwork and compatible controls
and presentation parts. All 180 RGBA button images (nine 20-slot packs) come from the existing kits.
The earlier performance-controls branch has a distinct original Obsidian
Ember pack, carried as Classic alongside the later muted Obsidian Matte. The pure C presentation, camera and sampler
policies and their original tests are preserved. The bounded PNG picker is
adapted from the same kit. No demo activation, offline license, protected-data
service, game-specific assets or game-specific patch is imported.

## Current build integration

The manually dispatched `build-ipa.yml` syncs the pinned engine, checks and
installs the source adapter, and compiles/links the real synthetic DmShellGame
target under the selected CPU profile before processing game inputs.
`install.py` recognizes the modern native source anchors and generates the
artwork header from the PNGs, with no external branch checkout at build time.
The header is embedded in the framework and images are decoded on demand.
It adds seven game settings to the generated launcher profile.

- Presentation: the original 480p/540p/720p/860p/1080p/native choices and
  memory/thermal/low-power Auto policy resize the actual Metal drawable,
  preserving native and external-display bounds. FPS presets provide
  defaults only for the title's existing supported FPS or presentation
  interval. Automatic keeps the registered FPS default.
- Controls: nine original PNG themes, Minimal (native lightweight shapes),
  Carbon (darker native shapes), System, individual PNG import, overall
  opacity, and virtual right-stick swipe area, sensitivity and inversion.
  The native shell editor still owns layout, size and stick position. The
  native pad still owns hit testing, physical controllers, game touches,
  motion, lifecycle and its single input publisher.
- The old standalone demo's PC/Hybrid keyboard-shaped overlay, arbitrary
  per-button sizing/styles, named JSON profile transfer, SceneKit preview
  and independent input bridge are not a drop-in replacement for this
  framework. They remain in their original experimental branch rather than
  adding a second publisher or claiming unimplemented game controls.
- The sampler policy was only a pure utility in the generic old kit. It
  cannot infer whether a currently bound texture is an ordinary color
  texture from the current renderer's sampler creation alone. Its test is
  retained, but the adapter does not enable it in the renderer. Existing
  per-title render scale, texture, frame pacing, and Metal pipeline options
  remain available. The old title-specific workflows' graphics, BC replay,
  shader and HLE patches are not applied to unrelated games.

Use the workflow's normal Secrets and encrypted output path. None of the kit
needs game data, keys or license secrets.

## Verification

From the repository root, after `python3 tools/engine.py sync`:

```sh
python3 -m unittest -v tools/tests/test_ios_runtime_kit.py
```

The tests validate all original images, C policies, source anchors, native
input ownership, and real settings-generator capability gates without game
files. The Actions synthetic framework check performs the full iOS compile
and link. A device session is still needed to verify visual layout,
interactive controls and measured FPS for a particular title. The adapter is only installed for this workflow and its synthetic CI check.
It does not change the upstream engine pin or normal launcher builds.

## Custom buttons from Files (landscape)

The shell creates `Documents/custom_buttons/layout.json` when it starts, without
overwriting an existing file. Game frameworks built with this adapter also create
the folder and read it at every game launch. In Files, open **On My iPhone > NX2Apple >
custom_buttons** and replace PNGs or edit the JSON. Return to the game or use
the built-in gear menu's **Reload custom buttons** action. No rebuild is needed
for subsequent edits. An existing game framework must be built with this adapter
once; replacing only the shell does not change an older framework's executable.

The JSON has `version: 1`, `enabled: true`, `opacity: 1.0`, and a `buttons` object.
Each entry has numeric `x` and `y` in [0,1] (centre fractions of safe area) and
`size` in [0.04,0.45] (width/diameter as a fraction of the shorter safe-area side).
The 18 exact filenames are A, B, X, Y, L, R, ZL, ZR, Plus, Minus, L3, R3,
Dpad_Up, Dpad_Down, Dpad_Left, Dpad_Right, L_Stick and R_Stick, each with `.png`.
The Plus and Minus artwork uses a 120:64 capsule footprint. PNGs may be
rectangular or square, up to 1024 pixels on each side and 4 MiB per file.
Missing, corrupt, oversized or non-PNG files use native-colored drawn shapes
at the configured places. Invalid individual numbers use the defaults.
A malformed layout or `enabled: false` restores the original native layout.
Delete layout.json to regenerate the template on the next launch or reload.

All keys use the same native touch ownership and input bits. Custom keys lock
at touch-down, including each D-pad direction. Sticks have fixed centres;
the native analog calculation still applies. The standard system gear remains
reachable, and the nearest button wins if layouts overlap; avoid covering the gear.
Tap mode, physical controllers, portrait and separated layouts retain native behaviour.
The JSON opacity controls the layer's overall alpha, multiplied by PNG transparency.
This is a shared layout across titles in the shell sandbox, not a per-game layout.
The custom layout replaces the built-in position/size preferences while enabled.

The `build-ipa.yml` workflow offers `build_mode: shell-only`, which ignores game
secrets even if configured. The legacy Generic IPA Builder (`build.yml`) also
offers `shell-only` and delegates to the same shell job, without passing the
secrets. Its existing legacy game-build path is unchanged. To compile a custom
game framework, use **Build unsigned iOS IPA** with `build_mode: auto` and the
existing authorized game input configuration. The standalone shell contains no
game framework and cannot run a game by itself; minimum iOS is still 26.
