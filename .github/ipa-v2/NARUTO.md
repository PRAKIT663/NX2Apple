# Generic IPA Builder V2 for Storm 4

Select branch `naruto-storm4-v2` on the build.yml workflow. The Naruto adapter targets the European release (01006CF00CF60000). It reuses the existing project's controls, Thai launcher, issuer and GL + NVN shader checks, with the compatible engine pinned in build.yml. The title ID is fixed. Changes to this branch run the controls job. A commit ending with `[build-naruto-v2]` also requests the full build with the defaults. Manual test_only builds skip all uploads.

| Launch setting | Default |
| --- | --- |
| iPhone 13 through 15 / Plus | Handheld, 32 MiB NVN upload budget. Auto caps the short edge at 540 pixels, or 480 on layout in low power or serious thermal state |
| 15 Pro and newer preset | Standard budget and 720p initial cap |
| Output choices | Auto, 480, 540, 720, 1080 or display size. The actual drawable can be smaller. Internal rendering can differ |
| FPS | Counter on, Metal HUD off, frame cap selectable in the launcher |
| Textures | GPU capability check with BC fallback. Optional on-device shader collection is off |

Use the existing NARUTO_GAME_URL, NARUTO_UPDATE_URL and NARUTO_DLC_URL secrets, or their generic equivalents Game_URL, Update_URL and DLC_URL, together with Keys_URL. Enable DLC for the two add-on files from the previous build. Use an ARTIFACT_PASSWORD of at least 16 characters. The public repository's artifacts contain encrypted inner ZIP files. Do not put credentials in the launch form, workflow or logs.

Extract the outer GitHub archive, then open the encrypted inner ZIP. Sign the slim IPA with your iOS signing tool. Place romfs.img and the aoc directory from the matching data archive in the app's Documents directory. Preserve saves and back up existing files before changing them. The activation code is separate from ZIP encryption. Verify menus, controls, gameplay, save / reload and sustained frame rate on a device.
