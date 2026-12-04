# Building from source

The launcher (see the [README](README.md)) runs the same scripts a terminal does. This page is the by-hand route, for advanced users, for development, or when the launcher is not an option: the tools, your `prod.keys`, and the IPA built from a terminal. Contributing rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Get the tools

This is the command-line route the launcher drives for you. The build is upstream's. Follow upstream's [README](https://github.com/seedds/nxnative) to install Xcode, Homebrew tools and the Python packages, then pack an IPA.

```bash
git clone https://github.com/<you>/NX2Apple.git
cd NX2Apple
python3 tools/engine.py sync                      # the engine (nxnative at the pin plus our patches) into engine/, about 80 MB
brew bundle --file=Brewfile                       # xcodegen, zstd, spirv-cross, glslang (the NSP script checks for it), .NET SDK
python3 -m venv .venv                             # Homebrew's Python refuses global pip installs (PEP 668)
.venv/bin/python -m pip install lz4 capstone fonttools zbic nsz "backports.zstd; python_version < '3.14'"
source .venv/bin/activate                         # so that python3 below is the venv's (in each new terminal)
```

## What you need on disk

Three things, none of which ship with the repository:

| What | Where it comes from | Used by |
|---|---|---|
| **`prod.keys`** | dumped from **your own console** (see below) | the extractor, to decrypt your game |
| **The game's NSPs** | dumped from your own cartridge or eShop purchases | the extractor |
| **Xcode + iOS SDK** | the App Store | the app build |

`prod.keys` is the console's key set — a text file of `name = hex value` lines (~230 entries:
`master_key_xx`, `titlekek_xx`, `header_key`, `key_area_key_application_xx`, …). Every Switch
homebrew tool reads this format. It is **not** tied to a specific game: one `prod.keys` decrypts
any of your games. The only requirement is that the file contains keys for the key generation
(firmware era) the game was packaged with — a current dump covers every retail game.

Where to put it is up to you. You pass the path with `-k`:

```bash
# any layout works, e.g.
~/keys/prod.keys
# or keep it beside the game's NSPs
~/Games/Hades2/prod.keys
```

```bash
python3 engine/scripts/build_ipa_from_nsp.py ~/Games/Hades2 -k ~/keys/prod.keys
```

How keys are dumped is documented across the Switch homebrew community (Lockpick_RCM from a
hacked console is the usual route). This repository does not cover that step and ships none of
it. Two practical notes from real dumps:

- **Malformed lines.** Some dumpers emit lines whose hex value has the wrong length (33 bad
  `master_kek_source_*` lines in one real dump), which makes the extraction tool refuse the whole
  file. Delete the offending lines and keep a backup of the original.
- **Updates.** An update NSP's ticket may carry a newer key generation than the base game's. The
  extractor reads the title key straight from the common ticket inside each NSP, so in practice
  both decrypt fine as long as `prod.keys` is reasonably current — verified here with a base
  game on generation 15 and its update on 16, using a keys file that only reached 15.

`backports.zstd` is needed for Tears of the Kingdom's zstd dictionaries. Other games do not use it.

## nxkit (Beta)

[nxkit](https://github.com/v0lumehi/nxkit) is a build tool in Rust (`nxb`) with its own runtime (`nxkit-host`), the fourth build engine of the Mac launcher. It makes Mac apps only, on macOS 26 or newer with Apple silicon. Choose it in Settings, Tools, Builder upstream, "nxkit (Beta)". The launcher then starts one program, `nxb build`, and never runs the build script:

```bash
NXB_NXKIT_HOST=<folder>/nxkit-host <folder>/nxb build <NSP folder> -k <prod.keys> --platform mac \
  -o <app> --work-dir ~/Library/Caches/NX2Apple/nxkit/<title ID> --progress json --title-id <title ID>
```

- The app bundles the pair `frontend/nxbuild.pin` names in `Contents/Resources/nxbuild/` (nxb, nxkit-host, MANIFEST.json). `frontend/tools/nxbuild.py fetch` checks the zip against the pin and the release's SHA256SUMS, and both programs against MANIFEST.json and SHA256SUMS, before anything is bundled.
- nxkit updates itself without a new launcher release, from the latest GitHub release, when "Update automatically when the app opens" is on, or with "…", Check for updates beside the engine. A release is installed only when its `SHA256SUMS.sig` verifies with the launcher's Ed25519 key (`NxkitUpdate.publicKey`), the ZIP and both programs match SHA256SUMS, and its MANIFEST.json is a format the launcher reads, for arm64 and this macOS. An unsigned release is named in the row and not installed. Versions go to `~/Library/Application Support/NX2Apple/nxkit/<version>/`, `state.json` names the one in use and the one before it ("…", Use previous version). The switch waits for a running nxkit build. The launcher runs the installed version when it is not older than the bundled one, else the bundled pair.
- `--progress json` prints one JSON event per line. The launcher shows them as its own stages and writes every line to the build log, whose first line names nxkit's version and nxkit-host's build.
- There is no fallback to the script. A failure shows nxb's exit code in words and its last lines (0 done, 1 error, 2 bad arguments, 3 damaged data, 4 not supported yet, 6 missing key, 130 interrupted).
- After a build, finished or failed, and after the first start of an app nxkit built, the launcher asks "Did it work?" once. An answer opens a prefilled game report in v0lumehi/nxkit in the browser (`NxkitFeedback.swift` has the form's field ids). Nothing is sent by itself, and the report has no keys and no paths.

## Build the IPA

The main build script packs a **slim IPA by default** (no RomFS inside, as the app reads the game's data from its folder on the device, `Documents/games/<id>/`), so the build above already produced it. To re-pack just the package later:

```bash
GAME=<title id> W=<work dir> PATCHED=<patched dir> \
  ROMFS=<RomFS dir> MSL_IOS=<shader dir> \
  engine/dm/ios/tools/build_ipa.sh <output.ipa>
```

`--full-romfs` (or `DM_FULL_ROMFS=1`) packs the RomFS into the package instead — upstream's
behaviour, only sensible for small games.

The RomFS no longer has to be packed into a shard archive: the build writes the game's data as a single `romfs.img`. Shard archives made earlier (`romfs.idx` with `romfs.00`, `romfs.01`, …) are no longer read; the launcher reports such a folder as having no game data, and the data is sent again once as a `romfs.img`.

## GitHub Actions: unsigned iOS IPA

Run **Build unsigned iOS IPA** in the Actions tab and select a Release CPU profile:

- `A16_Optimized`: Clang targets Apple A16 explicitly.
- `Universal_ARM64`: Clang uses its generic arm64 device target without the shell's default A18 CPU override.

Both produce an unsigned `DmShell.app` in a `Payload/` IPA, with the requested signing entitlements
as a separate plist. Before archiving, the workflow also compiles and links the real `DmShellGame`
host target with synthetic modules, verifying the selected profile's resolved flags and exported
glue. The fixture is never packaged. Without `GAME_URL` the artifact is explicitly shell-only.

The same workflow installs the original generic runtime kit into the disposable synced engine
before the synthetic framework link check. It has two additional inputs, independent of the
CPU profile:

| `runtime_performance` | Presentation output | Requested frame-rate default |
| --- | --- | --- |
| `automatic` (default) | 540p or 720p by memory class, lower under heat or Low Power Mode | Keep the registered title default |
| `performance` | 540p | 60 fps |
| `balanced` | 720p | 60 fps |
| `balanced_30` | 720p | 30 fps |
| `quality` | 1080p | 30 fps |
| `battery` | 540p | 30 fps |

The FPS default is only changed where the existing game profile actually offers the setting. The output cap
resizes the Metal presentation drawable, not the game's internal rendering or simulation. Frame
rate is an intended default, not a guarantee. Existing internal render-scale, upscaler, texture,
frame-generation and pipeline choices remain gated by the game profile.

The `touch_theme` input defaults to `ember` (Ember Energy). It brings the nine original PNG
artwork packs (including Classic from the earlier performance-controls branch), Minimal and Carbon styles, and the native System fallback into the correct
game framework. The running game's gear menu offers the theme, opacity, output resolution,
swipe-to-right-stick area, sensitivity, axis inversion, and per-button PNG import/reset.
The existing shell touch-layout editor remains the source of geometry, size and stick positions,
including the 2D, 3D and Tap modes. Physical controller and touchscreen routing are unchanged.
These settings apply when a real game framework is built. A shell-only IPA has no game overlay.

See [the runtime kit notes](tools/ios-performance-kit/README.md) for the source branches and
which old demo-only or renderer-specific features were intentionally not transplanted.

The game's own rewritten modules, profile, and runtime host are compiled together into its
`DmGame<title ID>.framework`. There is no game-independent drop-in core binary in this architecture.
For device packaging with real game frameworks, use the local path below or the
password-protected game workflow.

### Optional password-protected game build

For your own game dumps on a public or private repository, set the following repository Actions secrets
under **Settings → Secrets and variables → Actions**. Use direct HTTPS download URLs for files you
own and have the right to process, not sharing pages. The workflow is manual-only.

| Secret | Input |
| --- | --- |
| `GAME_URL` | One base game NSP, XCI, or NUP file. NSZ/XCZ are supported when the URL path ends with the corresponding compressed extension. |
| `KEYS_URL` | Your own `prod.keys`. Required for NSP/XCI/NSZ/XCZ, optional for NUP. |
| `UPDATE_URL` | Optional update NSP/XCI/NSZ/XCZ for the same base title. A NUP must already contain its updates. |
| `ARTIFACT_PASSWORD` | Required for game builds. Use a unique, randomly generated password (at least 16 characters, preferably 24 or more). Keep a copy locally. |

The game path runs the pinned engine's existing `--shell-framework` and build-seed pipeline,
using the selected Release profile. It checks the framework's RomFS identity, adds the shader
trailer to the matching image, and packs the framework into an unsigned standalone app.
The game name, Title ID and icon come from that same framework's extracted control or seed
metadata. The icon is rendered into an opaque 1024-pixel asset and device-sized PNGs before
archiving. The app opens directly on the game detail screen and uses a stable
`com.nx2apple.game.<lowercase title ID>` bundle identifier, independent of the CPU profile.
Missing game artwork or name stops the game build instead of publishing an NX2Apple-branded IPA.
The app is still unsigned and requires the matching RomFS to play.

The per-game bundle ID is different from the earlier shared shell ID: the first install
of this version uses a separate app container. Copy the matching RomFS and any saves you
want to keep to the new app's Documents directory. Sign with the same per-game bundle ID
on later installs to retain its container. Download two distinct artifacts from the run:

- `NX2Apple-<profile>-standalone-slim-unsigned`: an inner AES-256 encrypted
  `NX2Apple-<profile>-standalone-slim-unsigned-encrypted.zip`, containing the IPA and
  `Runtime.entitlements`, without RomFS.
- `NX2Apple-<profile>-romfs`: an inner AES-256 encrypted
  `NX2Apple-<profile>-romfs-encrypted.zip`, containing `games/<title ID>/romfs.img` for the
  corresponding path under the installed shell's Documents directory.

GitHub wraps each uploaded file in its own outer ZIP for download. Unpack that outer
archive and extract the inner ZIP with an AES-capable tool such as 7-Zip or Keka.
Enter the password from `ARTIFACT_PASSWORD` at the extraction prompt, not in a command
line or log. ZIP64 is enabled for large RomFS images, and every archive entry is AES-256
encrypted. ZIP entry names remain visible. There is no built-in default password: if
`ARTIFACT_PASSWORD` is missing or too short, the workflow stops before downloading inputs.

GitHub Actions artifacts and logs on a public repository can be accessed by people
with repository read access. Repository Secrets hide values, not the artifacts. Only
the encrypted ZIPs are uploaded for game builds. The workflow does not echo the URLs
or password, expose them to build tools, or upload downloaded packages, keys, seeds or
logs. Temporary inputs, work directories and the generated engine checkout are deleted
after packaging, and staged ZIPs are deleted after upload, with a final cleanup step on
failure or cancellation. Artifacts have a three-day retention. Keep the input URLs and
archive password private, do not distribute the decrypted contents or publish them in
releases, and download them only for personal use. The workflow handles one game
framework and one RomFS image, not multi-program games or add-on content. Large games
may exceed the runner's disk or time limits. If `GAME_URL` is unset, the workflow still
builds the original shell without requiring an artifact password.

## Local IPA with a game framework and runtime host

On an Apple silicon Mac with the Xcode 27.2 toolchain and the dependencies above, sync the engine,
activate the Python environment, and use a build seed already made by NX2Apple for a game you own.
Pass its matching local RomFS image. The helper runs the existing seed refresh and framework
pipeline, then embeds the resulting framework into a Release archive of the shell:

```bash
python3 tools/build_ios_ipa.py local-game --profile A16_Optimized \
  --seed /path/to/local/build-seed \
  --romfs-image /path/to/local/romfs.img \
  --output /path/to/new/local/output
```

The output directory must not exist yet and must be outside the repository. The IPA and requested
entitlements are in `artifacts/`. The matching copy of the game image, with the new shader trailer,
is under `DeviceData/games/<title ID>/romfs.img`; copy it to the same path under the installed shell's
Documents directory. The original image is not modified. This helper handles one game framework
and one RomFS image; use the launcher for multi-program games and add-on content. The helper will
not run in GitHub Actions with real game inputs (use the password-protected workflow above).
Do not upload unencrypted build seeds, keys, game code or game images to public CI artifacts
or commit them.

For the core, A16 uses `-mcpu=apple-a16 -O3 -DNDEBUG`. The generic profile uses
`-march=armv8.1-a+lse -O3 -DNDEBUG` because the host's assembly needs LSE atomics. Neither profile
drops the generated defines or Objective-C namespace header. `GCC_OPTIMIZATION_LEVEL=3`,
`SWIFT_OPTIMIZATION_LEVEL=-O` apply to the framework build too.
The core explicitly uses `LLVM_LTO=NO`. Its HLE macros emit file-local assembly
symbols (for example `_h_sk_Bind_bs` in two different translation units), which
collide when full LTO merges those units. The upstream host Makefile also
documents a big-stack entry/return layout failure with `-flto`. The independent
shell, which does not contain that host assembly, still uses `LLVM_LTO=YES`.
This no-LTO framework setting applies to the private game build as well as the
synthetic core link check and the local seed refresh.
Fast math remains a shell-only setting: the engine needs separate numeric correctness tests
before enabling it. The engine build is XcodeGen plus the host Makefile, not MoltenVK/CMake.

## Current iOS compatibility boundary

Both profiles still require iOS 26 or later. The original iPhone 15 shipped with iOS 17, so iOS 15
and 16 are not device deployment options for that model. Lowering the deployment target will not
make the current engine work on iOS 17 or 18:

| Component | Current requirement | What a legacy port requires |
| --- | --- | --- |
| Shell and Swift package | iOS 26, with newer SwiftUI features including Liquid Glass and availability-gated iOS 27 layout APIs | Backport observation, navigation, scroll positioning, sheets and UIKit appearance APIs, then test actual older devices |
| Core framework and shaders | iOS 26 in `dm/ios/project-framework.yml` and `MSL_MIN_iphoneos` in `dm/host/Makefile` | An older Metal shader target and a real legacy render path |
| NVN rendering | Metal 4 command queues, argument tables, residency sets and command allocators | Classic Metal rendering that implements the same commands and synchronization, not a disabled Metal 4 guard |

The engine explicitly refuses NVN rendering without Metal 4. Its classic GL/Vulkan path does not
implement a drop-in NVN fallback. Changing the OS version or CPU flags cannot change these facts.
A separate, tested renderer and frontend port is needed; this workflow does not label unsupported
binaries as iOS 15–18 compatible. A16 tuning does not guarantee a performance improvement.

There is a separate community compatibility engine
([widmonstertony/nxnative, ios16-ios17-compat](https://github.com/widmonstertony/nxnative/tree/117bfe2bc5e858e1d6d9f899b84b7600577c565d))
whose stated minimum is iOS 16.1, with a classic Metal renderer and its own TonTon Gamebox shell.
It is not the pinned engine or the DmShell frontend in this checkout. Integrating a compatible
renderer and backporting DmShell would require a separate compatibility port and validation
on iOS 17 and 18 hardware. The community branch does not establish iOS 15 or universal game support.

An unsigned IPA must be signed using an authorized provisioning profile before device installation.
The additional entitlement requests are not permissions granted by the OS. Increased memory does
not reserve all device RAM, extended addressing is device/OS dependent, and dynamic-codesigning
is restricted and may not be available to your signing team. Do not include unsupported entitlements
in the final signature.
