# Generic IPA Builder V2

Run the existing **build.yml** workflow on branch **generic-ipa-builder-v2**. A push to the V2 workflow or its adapter only runs preflight. Preflight uses a synthetic image and IPA fixture, a temporary test password, the pinned engine and Apple's SDK. It never requests game data or repository secrets. It does not install an app.

## Select a build

The default branch can show its older form. Always select the V2 branch and check the base title ID. To select all options from the GitHub CLI, run the following from this repository. Change the last flag to false only for a full build.

```sh
gh workflow run build.yml --ref generic-ipa-builder-v2 \
  -f 'device=iPhone 13 - 15 / 15 Plus (BC fallback)' \
  -f profile_id=01006A800016E000 -f resolution=540 \
  -f low_memory_mode=auto -f textures=auto -f shader_capture=false \
  -f show_fps=true -f compact=false -f diagnostics_only=true
```

| Input | Behavior |
| --- | --- |
| device | First preset uses reduced memory by default. Second uses the engine's standard budget. Both check the actual GPU at runtime. |
| profile_id | Exact base ID passed to the engine. Blank enables automatic selection from generic inputs. |
| resolution | Editable initial drawable height of 480, 540, 720 or 1080 pixels, limited by the screen. Auto selects 540 in low memory mode and 720 otherwise. This does not set internal 3D resolution. |
| low_memory_mode | On sets handheld, SDR, standard scaling and frame generation off as initial choices. NVN gets a 32 MiB upload source budget per batch. Large textures may exceed this. Off preserves the profile defaults. |
| textures | On the NVN fallback path, auto prefers ASTC for BC1–3, bc1 limits this to BC1 and rgba disables ASTC conversion. Use rgba for visual comparison, as it can raise memory use. |
| shader_capture | Optional on-device debugging. Missing NVN programs go to MissingNVN and GL sources to CapturedGL in Documents. May increase memory and disk use. No captures are sent to Actions. |
| show_fps | Initial frame counter setting. Previously saved settings or Documents/env.txt can override defaults. |
| compact | Passes --gpu none to omit offline pipeline archives. The first launch can take longer. Other shader data is still needed. |

## Private inputs and results

For a full build use repository secrets Keys_URL and ARTIFACT_PASSWORD. Keep both private. Use your own authorized inputs. The exact ID 01006A800016E000 selects the existing Smash 13.0.5 integration, touch layout, pinned peanuts-native archive reader and checked Thai patch, with SMASH_GAME_URL, SMASH_UPDATE_URL and SMASH_PATCH_URL. Other IDs use Game_URL and optional Update_URL. This path accepts single-program packages with external RomFS. Generic builds keep the engine's touch layout. Compatibility depends on the title and build.

Full builds verify the external image size and index against romfs.id, the IPA structure, launcher defaults and runtime switches. Download V2-IPA and V2-GameData from the same run. Extract each outer Actions archive, then unlock its inner AES-256 ZIP with ARTIFACT_PASSWORD. Keep the unsigned IPA and romfs.img together. Signing is a separate step. Back up saves before device testing.

V2-Diagnostics contains a JSON report. V2-Build-Logs contains packer output if available. Both use the same encryption. On a public repository, anyone with access to Actions artifacts can download the encrypted bytes. Keep a strong unique password and never publish raw logs. Retention is seven days. No public release is created.

## Local checks

In a clean disposable checkout of the pinned engine with pyzipper 0.3.6 installed, run python3 /path/to/NX2Apple/.github/ipa-v2/test_builder.py -v. The configure step alters a disposable checkout and is applied once per run. The tests cover adapter compatibility, choice validation, encryption, pairing and diagnostics. Only a full build and a real phone can verify gameplay and rendering.
