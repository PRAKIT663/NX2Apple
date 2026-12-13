# Files controller for the Generic IPA Builder

Open **Actions → NxNative - Generic IPA Builder → Run workflow** and select your branch.

- **shell** (default) builds the unsigned NX2Apple library for iOS 26+ with a controller preview. It needs no NSP, private key or game profile. Sign the IPA before installing. Tap the gamepad icon at the bottom right, then the circular arrow to reload. The preview uses labels for missing images. An orange reload arrow indicates that the layout is disabled or unreadable. This shell has no compiled game code and cannot play a game from a RomFS image alone.
- **game** builds a standalone app using the existing game inputs and selected device engine. Build and install this version once for actual gameplay. A previously installed app or a separate title workflow does not acquire this feature automatically.

## Edit a skin

1. Launch the installed app. In **Files → On My iPhone → [app name] → custom_buttons**, open the generated `layout.json` in a text editor. Each installed app has its own folder. Copy your preview files to the game app when ready.
2. Add any of the following names with the exact spelling and a `.png` extension. A transparent square PNG works well. Missing or unreadable images use the built-in drawing for that control. Use a static PNG up to 8 MiB and 4096 pixels per side. Thumbnails decode at up to 512 pixels.
   - A, B, X, Y, L, R, ZL, ZR, Plus, Minus, L3, R3
   - Dpad_Up, Dpad_Down, Dpad_Left, Dpad_Right, L_Stick, R_Stick
3. Save, then return to the game from Files or relaunch it. No further build or signing is needed for skin changes.

Example for `Y.png` with the other controls at defaults

```json
{
  "enabled": true,
  "opacity": 1,
  "buttons": {
    "Y": { "x": 0.77, "y": 0.615, "size": 58, "opacity": 0.85 }
  }
}
```

- Centers use the safe control area. The top left is (0, 0), the bottom right is (1, 1). Positions near edges are kept inside. Size is the diameter in reference points (16–320), scaled from a 760 × 360 area. Keep controls apart and leave space for the settings gear.
- Global opacity multiplies each button's opacity (0–1). Zero makes the control invisible but keeps its touch area. Game settings for Tap mode, hidden buttons and hardware controllers still apply. The Files layout uses two fixed sticks and overrides the native position editor in normal play.
- Set `"enabled": false` to use the original game controls. Invalid JSON or a file over 64 KiB also restores native controls. Individual invalid fields use defaults. Back up and remove just `layout.json` to regenerate the template on next launch. Existing files are never overwritten.

## Integration and checks

The workflow installs these sources into a disposable checkout. The game adapter targets `dm/ios/Sources/DmGamepad.m` and `main.m` in the pinned engines. The shell adapter targets `frontend-ios/Shell/App/ShellMain.m`. Both link ImageIO in their XcodeGen project. Run `python3 .github/custom-buttons/test_overlay.py` in NX2Apple or point the same script at a clean engine by running it from the engine root. The tests use temporary copies. After changing an engine pin, test both device choices.

On a device, move one button, hold each stick while tapping another button, check a diagonal, rotate, and remove one PNG. Verify the old hit area is gone, the other PNGs survive reload, and the restored control responds. Check the layout again with a hardware controller connected and disconnected.
