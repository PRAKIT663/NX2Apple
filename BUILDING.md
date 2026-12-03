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

## GitHub Actions: unsigned IPA with optional private build seed

Run **Build unsigned iOS shell IPA** from the Actions tab and choose a profile:

| Profile | Renderer and minimum iOS | Blank input | Prepared seed input |
| --- | --- | --- | --- |
| A16_Optimized | Current pinned Metal 4 engine, iOS 26 | Modern DmShell library | Single-game DmIOS app, embedded DmGame framework |
| Universal_ARM64 | Pinned classic Metal compatibility fork, iOS 17 | Compatibility fork's NXGameLibrary UI-only shell | Single-game DmIOS app with classic renderer |

The legacy dependency is [widmonstertony/nxnative at 28fd8026ec5e](https://github.com/widmonstertony/nxnative/tree/28fd8026ec5e5febaad9528e750fe5971e06c465),
from the compatibility fork’s integrated main, with a conservative older-GPU capability target.
The historical ios16-ios17-compat tip lacked required host and UI linker symbols. The pinned
integrated revision contains the legacy audio, loader, rotation and controller implementations. Its own compatible launcher is used rather
than forcing the modern SwiftUI package to compile against iOS 17. This is a separate
build-time renderer and UI route, not a runtime Metal 4 fallback or a port of every modern
ShellUI feature. The blank legacy shell is a UI-only library, not a game importer.
The current multi-game DmShell and its SwiftUI package are unchanged at iOS 26.

Leave `game_seed_url` empty to build a shell-only IPA. For a single-title standalone IPA
with game data, use a trusted ZIP of your own already prepared data (schema 1):

```text
input.zip
├── seed/
│   ├── seed.json
│   ├── ExeFS/
│   └── shader/
│       ├── pkg/
│       └── ios/
└── romfs.img
```

Include the full registered build seed from the existing local launcher and its exact matching
RomFS image. Preserve the seed's structure and metadata. A single registered base title with
its matching update is supported. Custom profile scripts, multi-program titles, add-on
content, JIT inputs and external HTML are not accepted by this hosted packager.
Raw NSP, XCI, NSZ or NCA packages, keys and signing certificates are not accepted.
In the device library, Game data chooses a folder containing already built `romfs.img`,
not a raw NSP or a compiled framework.

The link must be a public-address HTTPS URL that returns the ZIP directly with HTTP 200
(no redirects or embedded credentials). Use only your own trusted build archive.
Workflow inputs can appear in dispatch metadata, so do not put account tokens or passwords
in the URL. The download is bounded to 16 GiB, the extracted size to 24 GiB, and the
runner must have sufficient disk space for the build. Archives with invalid paths, links,
special files, duplicate names, scripts or signing material are rejected before extraction.
Game-input runs are permitted only in a private repository. Scratch archives, extracted
inputs and build intermediates are cleaned after the build, including on ordinary failure.
Only the IPA and requested entitlement plist are uploaded (seven-day retention).

With an input, the modern pipeline uses the existing single-game `--framework --romfs bundle`
route. Legacy packaging converts the prepared ExeFS and exact base RomFS into the compatible
engine's extracted-folder input, discards the modern shader trailer from a copy, and rebuilds
the shaders for the legacy chain using its resource audit. The two shader chains are not
interchangeable. Both outputs are verified against their actual Info.plist and executable
Mach-O minimum OS, arm64 architecture and bundled RomFS before publishing. The modern
standalone also verifies the embedded framework and host CPU profile.
The standalone UI is the engine's per-game launcher, not the modern multi-game library.

Do not assume an archive build establishes gameplay or performance on every iPhone 13 or newer.
The selected game's profile, GPU capabilities, resources and shader audit must all be
compatible, and a hosted runner may lack the GPU needed for some build stages.
Large IPAs may exceed installation or runner limits. No installation or signing is
performed on a device. The user must sign with a valid profile.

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
not run in GitHub Actions with real game inputs. Do not upload your build seeds, keys, game code,
or game images to public CI artifacts or commit them.

For the modern local and CI core build, A16 uses `-mcpu=apple-a16 -O3 -DNDEBUG`. The generic profile uses
`-march=armv8.1-a+lse -O3 -DNDEBUG` because the host's assembly needs LSE atomics. Neither profile
drops the generated defines or Objective-C namespace header. `GCC_OPTIMIZATION_LEVEL=3`,
`SWIFT_OPTIMIZATION_LEVEL=-O` apply to the framework build too.
The core explicitly uses `LLVM_LTO=NO`. Its HLE macros emit file-local assembly
symbols (for example `_h_sk_Bind_bs` in two different translation units), which
collide when full LTO merges those units. The upstream host Makefile also
documents a big-stack entry/return layout failure with `-flto`. The shell,
which does not contain that host assembly, still uses `LLVM_LTO=YES`.
Fast math remains a shell-only setting: the engine needs separate numeric correctness tests
before enabling it. The engine build is XcodeGen plus the host Makefile, not MoltenVK/CMake.

## Current iOS compatibility boundary

The modern DmShell and Metal 4 NVN engine require iOS 26. Lowering their deployment
target does not port SwiftUI or the GPU renderer. The workflow exposes the pinned
community classic Metal implementation and its own launcher as the iOS 17 build
target instead. Its minimum OS does not establish compatibility of every game
or GPU. It is not a complete backport of DmShell's modern SwiftUI interface,
nor does it enable Metal 4 on iOS 17–18. On-device graphics and thermal tests
are still necessary. A16 tuning does not guarantee a performance improvement.

An unsigned IPA must be signed using an authorized provisioning profile before device installation.
The additional entitlement requests are not permissions granted by the OS. Increased memory does
not reserve all device RAM, extended addressing is device/OS dependent, and dynamic-codesigning
is restricted and may not be available to your signing team. Do not include unsupported entitlements
in the final signature.
