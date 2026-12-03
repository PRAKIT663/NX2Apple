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

Version 1.3 adds an original geometric SceneKit orientation test. Swipe
unused space to rotate the camera relative to finger movement, concurrently
with other touch controls. Choose the swipe zone, sensitivity and axis
inversion in Thai, and reset the viewing direction at any time.

The optional apply_runtime_camera.py adapter adds camera preferences to a
recognized generic iOS host after apply_runtime_display.py,
apply_runtime_controls.py and apply_runtime_skin_import.py. It uses the
existing virtual right-stick mapping, not raw mouse input, and does not
alter physical controllers, Tap mode, left-stick or face-button ownership.
An app must support right-stick camera control. No existing game has been
rebuilt or modified by this kit. The full demo editor is still a separate
test application, not a production game integration.

Version 1.4 has two editable touch layouts: the previous virtual gamepad
and a keyboard-shaped PC-style preset. WASD maps to a normalized virtual
left-stick vector (opposites cancel, diagonals are normalized). Eight
action keycaps can be relabeled and assigned to known controller slots.
Each layout has separate stored positions and per-key sizes, and the
layout choice, bindings, artwork, camera settings and profiles travel
with the saved profile package. The original 3D preview now also walks
relative to its viewing direction. These are app-owned virtual controller
events, not native Windows keyboard/mouse execution or a title-specific
key mapping.

Version 1.5 adds Hybrid mode. Analog, virtual controller buttons and
keyboard-shaped controls can be displayed and held together. The default
mixed layout includes Space, Shift, Q and E, with the remaining PC keys
available through individual visibility controls. Its positions, per-key
sizes and visibility persist independently of the previous layouts.
Digital and analog movement combine with a unit-vector cap, and duplicate
logical button mappings are merged without losing a still-held action.

Version 1.6 provides ten original themes: Ember Energy, Obsidian Matte,
Minimal, Carbon, Arctic Frost, Crimson, Jade, Amethyst, Steel and
Sandstone. Six new 20-slot transparent PNG sets are generated from
geometric artwork. PC and Hybrid keycaps use matching accents. A bounded
lazy image cache loads artwork on demand rather than decoding all packs
at launch. Imported per-profile overrides still take priority.

Version 1.7 separates button form from color theme. Each profile can use
theme artwork, circle, rounded square, octagon, diamond, capsule,
transparent outline or text-only buttons. Global defaults and independent
slot overrides include text/icon/both, muted accent, custom short label,
a built-in system-symbol allowlist, and individual opacity. These choices
apply to gamepad, PC and Hybrid layouts, and are saved/exported in the
profile. Imported PNGs retain priority. A visual label or symbol never
changes the underlying controller slot.

Version 1.8 combines the original public encrypted-archive fixture with
the existing control editor and signed offline fixture. It reuses the
previous encrypted fixture unchanged, checks actual authenticated bytes
before unlocking, and tests denial before activation, after expiry and
after simulated revocation. A shorter package key grant is never
automatically extended to 24 hours. No production server, game data,
or production key is used.
