# iOS compatibility probe

An independent synthetic Metal device diagnostic for the experimental branch.
No activation screen, credentials, keys, game data or borrowed assets are included.

The probe reports native BC support, process memory headroom and thermal state.
It runs a procedural RGBA8 GPU texture write and readback, validates selected
pixels and reports the measured GPU command time. This is not an emulator or
a playable game, and a passing probe does not establish game compatibility.

The workflow produces an unsigned application archive for iOS 26 or newer.
Device installation requires the owner's normal Apple signing arrangement.
