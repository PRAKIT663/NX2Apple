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

## GitHub Actions: unsigned iOS shell IPA and optional separate game data

Run **Build unsigned iOS shell IPA** from the Actions tab and choose a profile:

| Profile | Core device CPU flags | Renderer and minimum iOS |
| --- | --- | --- |
| A16_Optimized | `-O3 -mcpu=apple-a16` | Current pinned Metal 4 engine, iOS 26 |
| Universal_ARM64 | `-O3 -march=armv8.1-a+lse` | Same pinned Metal 4 engine, iOS 26 |

The generic ARM64 profile does not use an Apple-specific CPU target. The host requires
LSE atomics, which are available on A15 and newer. Both profiles use the same modern
DmShell, SwiftUI package and graphics stack. This is not an iOS 17/18 backport.
Device and game compatibility, including GPUs that lack BC hardware compression, still
requires on-device testing. A16 tuning does not apply to older CPUs.

Leave `game_seed_url` empty to build the ordinary empty unsigned library shell. A
private repository can also build one prepared game by providing a trusted direct URL
to the following ZIP layout (schema 1):

```text
input.zip
├── seed/
│   ├── seed.json
│   ├── icon.jpg
│   ├── ExeFS/
│   └── shader/
│       ├── pkg/
│       └── ios/
└── romfs.img
```

Include the full registered build seed from the existing local launcher and its exact matching
RomFS image. Preserve the seed's structure and metadata. A single registered base title with
its matching update is supported. Include the game's original icon as `seed/icon.jpg`. Custom profile scripts, multi-program titles, add-on
content, JIT inputs and external HTML are not accepted by this hosted packager.
Raw NSP, XCI, NSZ or NCA packages, keys and signing certificates are not accepted.
The runner identifies the downloaded content rather than trusting its filename or URL
suffix. Raw NSP/PFS0 archives and non-ZIP responses fail before the framework compile.
Never upload console keys or key URLs to the hosted build; private repositories still
retain workflow dispatch metadata. Use an authorized, already-prepared build export.
The device Game data picker selects a folder with a built RomFS image, not a raw NSP.

The URL must use HTTPS, resolve to public IP addresses and return the ZIP directly with HTTP
200 (no redirects or embedded credentials). Use only your own trusted build archive.
Workflow inputs can appear in dispatch metadata, so do not put account tokens or passwords
in the URL. The download is bounded to 16 GiB, the extracted size to 24 GiB, and the
runner must have sufficient disk space for build intermediates. Archives with invalid paths,
links, special files, duplicate names, scripts or signing material are rejected.
Game-input runs are permitted only in a private repository.

A populated build compiles the game's own `DmShellGame` host and embeds its single
`DmGame<title ID>.framework` in a standalone app. Its Home Screen name, version and
AppIcon come from the compiled game manifest and icon; its bundle ID is
`org.nxnative.game.<lowercase title ID>` independently of CPU profile. It starts with
that game's cover and settings; Play becomes available when the matching game data
is present. Non-numeric version labels are retained in `DMGameDisplayVersion`, with
a valid numeric iOS version as fallback. Offline PSO archives are disabled
for this hosted path to keep the IPA small. The workflow produces two private artifacts:

1. **NX2Apple-<profile>-standalone-slim-unsigned**: standalone Slim IPA and entitlements,
   containing the shell and single compiled framework, without RomFS.
2. **NX2Apple-<profile>-game-data**: `<title ID>/romfs.img`, copied from the matched input
   and updated with the shader trailer required by the freshly built framework.

Extract the second artifact and place the image under Files → On My iPhone → <game name> →
`games/<title ID>/romfs.img`, or select its folder using the Game data picker in the game settings.
The IPA must be signed with an authorized provisioning profile before installation.
The original image is not modified. The workflow verifies the archive metadata, actual
arm64 Mach-O minimum iOS 26.0 for the shell and framework, and the absence of RomFS
inside the IPA. Scratch downloads and build intermediates are cleaned on ordinary
success or failure. Both scratch and packaging outputs are under the workflow's temporary
output folder, removed by its unconditional cleanup step after artifact upload
(seven-day retention). Empty-input builds upload only the shell artifact.

The hosted framework compile/link fixture uses synthetic data, not a game. A real
game build requires a compatible prepared seed and may need resources unavailable on
a virtual Mac runner. Successful builds do not establish gameplay or performance.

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

Both profiles use the modern iOS 26 DmShell and SwiftUI package, and the pinned Metal 4 renderer.
They do not include a legacy renderer or alter the deployment target to iOS 17–18.
The generic CPU ISA is compatible with A15 and newer, but OS availability, GPU
features, memory, signing and individual game compatibility remain separate requirements.
On-device testing is necessary before claiming support for an iPhone model or game.

An unsigned IPA must be signed using an authorized provisioning profile before device installation.
The additional entitlement requests are not permissions granted by the OS. Increased memory does
not reserve all device RAM, extended addressing is device/OS dependent, and dynamic-codesigning
is restricted and may not be available to your signing team. Do not include unsupported entitlements
in the final signature.
