# Mortal Kombat 1 (draft)

The steps behind `.github/workflows/build-mortal-kombat-1.yml`: checks of the packages, add-on content, the launcher's rows and the finished IPA. Never run yet. Started by hand only, `check` is the default and builds nothing.

- `mk1.py`, `menu.py`, `dlc_requires.py`: the steps. `tests/test_mk1.py` tests them with made-up packages
- `profile/game.tsv.draft`: the values only the game's files can give say TODO. `build` needs a reviewed `profile/game.tsv`
- `patches/dlc.patch`: `Documents/DLC` in the app, applied to the pinned engine at build time
- `nxperf/`: the optional performance library, off by default

The game, update and add-on links are repository secrets (`MK1_GAME_URL`, `MK1_UPDATE_URL`, `MK1_DLC_URL`). Never commit links, keys, game files or data taken from a game. The guide in Thai is [README.th.md](README.th.md).
