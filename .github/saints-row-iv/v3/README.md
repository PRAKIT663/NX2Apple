# Saints Row IV for iOS V3

This standalone build uses the V2 game profile survey, shader importer and external RomFS. The separate workflow is `saints-row-iv-v3.yml`. It uses the V2 input secrets and an artifact password of at least 16 characters. Select fallback for iPhone 13. The engine targets iOS 26 or later. The check against the encrypted IPA from run 48970414715 is optional. A MATCH means the engine accepts an intact V2 image by size and index. Use the accompanying V3 image if the result is different or unknown.

The existing Worker accepts the game slug `saints-row-iv` at POST /issue. Use the administrator shortcut with the existing Authorization header and change only the game field. Do not include the administrator token in the app. Enter the 36-character code online once. The app checks at launch, stores a device-only Keychain receipt for network outages and clears it after an explicit denial. Revocation requires a successful online check. The separate Naruto offline issuer does not apply here.

Sign the IPA before installing. Keep the original bundle ID and signing team when updating. Back up saves first. For the separate game image, use the app's Files folder with `romfs.img` at its root.

Launch once to create `custom_buttons/layout.json`. The default purple and gold drawing responds to presses. Drop in any matching static PNG and return to the app to reload. Names are A, B, X, Y, ZL, ZR, L, R, L3, R3, Plus, Minus, L_Stick, R_Stick and Dpad_Up, Dpad_Down, Dpad_Left, Dpad_Right. The controller is pinned to the same commit as the shell preview. Edit each button's x and y within 0–1, size in reference points and opacity within 0–1. Set enabled to false to use the built-in layout editor.

Output caps the drawable short edge and preserves aspect ratio. Adaptive selects 540p or 480p during thermal pressure or Low Power Mode. FPS is a target, subject to game timing and device load. Restart after changing FPS or Low Memory. The latter limits NVN source uploads per batch to 32 MiB. It does not cap total memory.
