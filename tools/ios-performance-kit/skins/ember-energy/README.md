# Ember Energy: original touch skin

20 original transparent 160 × 160 RGBA images with muted orange/navy outlines
and high-contrast labels. The icons are a proposed visual mapping, not an
assertion about any title's actual input bindings. Import each named image
through the existing image picker where supported. The old default artwork
remains unchanged.

The standalone ControlOfflineDemo app uses only these images and a public
synthetic authorization fixture. First activate the local fixture, then
use the offline check (including with airplane mode enabled). Expiry and
revocation checks do not contact a server. Test signing occurs locally and
is not a production activation mechanism. The app contains no game files.

Version 1.1 adds a native customization editor in the standalone demo.
Choose Ember Energy, Obsidian Matte, Minimal or Carbon, adjust global size
and opacity, adjust individual button sizes and drag positions within the
available control canvas. Up to eight named profiles persist locally,
including their own normalized PNG overrides. Selecting or resetting a
profile never modifies the offline authorization cache. Layout editing is
visual only while locked. The original 24-hour synthetic fixture tests
remain available unchanged.

Version 1.2 adds a validated JSON profile export/import format including
normalized PNG overrides, optional hidden buttons and controller-aware
visibility, touch tracking for simultaneous independent fingers, joystick
sensitivity/dead zone, and optional light haptic feedback. The demo shows
display-link callback FPS, average callback interval, app resident memory,
thermal state, recommended performance targets, and remaining synthetic
offline-session time. The displayed targets do not control a real game
renderer. The reconnect event rechecks the local fixture only. An optional
source-only OfflineReconnectMonitor adapter is available for apps with an
authorized existing network client.
