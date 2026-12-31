# Mortal Kombat 1 (draft)

The steps behind `.github/workflows/build-mortal-kombat-1.yml`: checks of the packages, add-on content, the launcher's rows and the finished IPA. Never run yet. Started by hand only, `check` is the default and builds nothing.

- `mk1.py`, `menu.py`, `dlc_requires.py`: the steps. `tests/test_mk1.py` tests them with made-up packages
- `app.py`, `MK1Activation.h`: the resolution by phone model, removable touch buttons with `Documents/custom_buttons/layout.json`, and the activation gate (the Dragon Ball one, game name `mortal-kombat-1`)
- `compile.sh`: compiles the changed app files for the iPhone, without a game file (mode `code`)
- `seeds/`: shader lists recorded on a phone, for the next build
- `alloc.py`: checks that the app replaces Unreal's own allocator, which asks for more addresses than an iPhone has
- `engine.py`: gives the engine the layout of this game's allocator, and keeps the shader split from reading the 38 GB `.ucas` into memory
- `watch.py`: runs the packer with a watch on memory, swap, disk and time, and stops it with the step named before the machine is lost
- `fetch.py`: a large direct download in several ranges, with progress and without the address
- `profile/game.tsv`: the reviewed profile of update 1.29.0. `build` compares it with the files and stops on any difference
- `profile/game.tsv.draft`: the values only the game's files can give say TODO. `build` needs a reviewed `profile/game.tsv`
- `patches/dlc.patch`: `Documents/DLC` in the app, applied to the pinned engine at build time
- `nxperf/`: the performance library of the Dragon Ball build. What it does not find in this game is left out

The game, update and add-on links are repository secrets (`MK1_GAME_URL`, `MK1_UPDATE_URL`, `MK1_DLC_URL`). Never commit links, keys, game files or data taken from a game. The guide in Thai is [README.th.md](README.th.md).

A build that is stopped keeps the shaders it translated, encrypted with `ARTIFACT_PASSWORD`, as the artifact `mk1-shaders` for three days; the next build goes on from there.
