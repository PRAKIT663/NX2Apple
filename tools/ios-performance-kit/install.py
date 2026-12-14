#!/usr/bin/env python3
"""Adapt the original generic iOS kit to the synced DmShellGame source.

The engine checkout is disposable. This changes only the iOS build used by
build-ipa.yml and keeps the native pad geometry, controller publisher, game
profile gates, and framework/shell packaging flow. No license or game data.
"""
import argparse
import base64
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SLOTS = ("A", "B", "X", "Y", "L", "R", "ZL", "ZR", "LS", "RS",
         "DLEFT", "DUP", "DRIGHT", "DDOWN", "PAUSE", "MINUS", "PLUS",
         "GEAR", "STICK_RING", "STICK_KNOB")
ARTWORK = {
    "ember": HERE / "skins/ember-energy", "bronze": HERE / "controls",
    "classic": HERE / "skins/legacy-obsidian",
    **{theme: HERE / "skins/palettes" / theme
       for theme in ("arctic", "crimson", "jade", "amethyst", "steel", "sandstone")},
}
THEMES = (
    ("ember", "Ember Energy"), ("bronze", "Obsidian Matte"),
    ("classic", "Obsidian Ember (classic)"),
    ("arctic", "Arctic Frost"), ("crimson", "Crimson"), ("jade", "Jade"),
    ("amethyst", "Amethyst"), ("steel", "Steel"), ("sandstone", "Sandstone"),
    ("minimal", "Minimal"), ("dark", "Carbon"), ("system", "System"),
)
# The old demo's output-height and FPS recommendations. Keep the title's
# registered FPS default in Automatic mode, since the actual game's timing
# cannot be changed just because a preview scene can run at 60 fps.
PERFORMANCE = {"automatic": ("auto", None), "performance": ("540", "60"),
               "balanced": ("720", "60"), "balanced_30": ("720", "30"), "quality": ("1080", "30"),
               "battery": ("540", "30")}
MARKER = "NX2Apple generic runtime kit"


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Incompatible synced iOS engine anchor: " + old[:100])
    return text.replace(old, new, 1)


def artwork_header():
    """Embed the exact user-authored artwork. Only the selected images decode."""
    lines = ["// Generated from the original 9 control artwork packs.",
             "#pragma once", "#import <UIKit/UIKit.h>", "#include <string.h>",
             "typedef struct { const char *theme, *slot, *data; } dm_skin_entry;",
             "static const dm_skin_entry dm_skin_entries[] = {"]
    for theme, folder in ARTWORK.items():
        if {p.stem for p in folder.glob("*.png")} != set(SLOTS):
            raise ValueError(f"Unexpected control artwork pack: {theme}")
        for slot in SLOTS:
            raw = (folder / (slot + ".png")).read_bytes()
            if (len(raw) < 26 or raw[:8] != b"\x89PNG\r\n\x1a\n"
                    or struct.unpack(">IIBB", raw[16:26]) != (160, 160, 8, 6)):
                raise ValueError(f"Invalid original PNG: {theme}/{slot}")
            encoded = base64.b64encode(raw).decode("ascii")
            lines.append(f'    {{"{theme}", "{slot}",')
            lines.extend(f'        "{encoded[i:i+960]}"' for i in range(0, len(encoded), 960))
            lines.append("    },")
    lines += ["};",
              "static UIImage *dm_builtin_skin_image(NSString *theme, NSString *slot) {",
              "    for (size_t i = 0; i < sizeof(dm_skin_entries)/sizeof(dm_skin_entries[0]); ++i) {",
              "        const dm_skin_entry *entry = &dm_skin_entries[i];",
              "        if ([theme isEqualToString:@(entry->theme)] && [slot isEqualToString:@(entry->slot)]) {",
              "            NSData *bytes = [[NSData alloc] initWithBase64EncodedString:@(entry->data) options:0];",
              "            return [UIImage imageWithData:bytes scale:3];",
              "        }",
              "    }",
              "    return nil;  // native shape fallback for System, Minimal and Carbon",
              "}", ""]
    return "\n".join(lines)


def rows(performance, theme):
    height, _ = PERFORMANCE[performance]
    return [
        ("DM_OUTPUT_SCALE", "Output resolution", height, "Game",
         (("auto", "Automatic"), ("480", "480p"), ("540", "540p"), ("720", "720p"),
          ("860", "860p"), ("1080", "1080p"), ("0", "Native")),
         "Limits the Metal presentation drawable, not the game's internal 3D resolution. Automatic follows memory and thermal state."),
        ("DM_TOUCH_THEME", "Touch artwork", theme, "Controls", THEMES,
         "Original touch artwork on the native controls. Does not change hit areas."),
        ("DM_TOUCH_OPACITY", "Touch opacity", "1", "Controls",
         (("0.25", "25%"), ("0.5", "50%"), ("0.75", "75%"), ("1", "100%")),
         "Adjusts the individual native control layers."),
        ("DM_CAMERA_AREA", "Swipe camera area", "1", "Controls",
         (("0", "Off"), ("1", "Right third"), ("2", "Right half"), ("3", "Free area")),
         "Where an unclaimed touch may hold the virtual right stick in 3D layout."),
        ("DM_CAMERA_GAIN", "Swipe camera sensitivity", "1", "Controls",
         (("0.5", "50%"), ("0.75", "75%"), ("1", "100%"), ("1.25", "125%"),
          ("1.5", "150%"), ("2", "200%")),
         "Applies only to the virtual right stick."),
        ("DM_CAMERA_INVERT_X", "Invert swipe camera X", "0", "Controls", None,
         "Reverses the virtual right stick horizontally."),
        ("DM_CAMERA_INVERT_Y", "Invert swipe camera Y", "0", "Controls", None,
         "Reverses the virtual right stick vertically."),
    ]


def settings_table(text, performance, theme):
    extra = rows(performance, theme)
    vars_ = {row[0] for row in extra}
    existing = text.splitlines()
    if vars_ & {r.split("\t")[0] for r in existing}:
        raise ValueError("The runtime settings already exist in the synced engine")
    # Preserve all game/profile visibility and option conditions. Applying a
    # preset to an unsupported game must not invent a frame-rate setting.
    _, fps = PERFORMANCE[performance]
    if fps is not None:
        for var, value in (("DM_FPS_TARGET", fps), ("DM_PRESENT_INTERVAL", "display" if fps == "60" else "game")):
            matches = [i for i, line in enumerate(existing) if line.startswith(var + "\t")]
            if len(matches) != 1:
                raise ValueError(f"Incompatible frame-rate setting: {var}")
            i = matches[0]
            fields = existing[i].split("\t")
            if fields[1] != "choice" or not any(o.startswith(value + "=") for o in fields[2].split(",")):
                raise ValueError(f"The current engine does not offer {var}={value}")
            fields[3] = value + "|" + fields[3]   # iOS default only
            existing[i] = "\t".join(fields)
    for var, label, default, section, options, note in extra:
        values = ",".join(f"{a}={b}" for a, b in options) if options else "-"
        kind = "choice" if options else "toggle"
        existing.append("\t".join((var, kind, values, default, "platform:ios", section, label, note, "level=basic")))
    return "\n".join(existing) + "\n"


def patch_front(text):
    text = one(text, "#include <errno.h>", '#include <errno.h>\n#include <stdlib.h>\n#include "presentation_policy.h"\n#include "runtime_kit_defaults.h"')
    text = one(text, "void dm_gamepad_active(void);", "void dm_gamepad_active(void);\nvoid dm_gamepad_runtime_style_changed(void);")
    start = "- (void)layoutSubviews {   // render at the pixels of the screen the view is on (an iPad window can move to another), at most maxPixelWidth across"
    stop = "\n}\n@end\nstatic void tv_attach(void);"
    if text.count(start) != 1:
        raise ValueError("Incompatible presentation view")
    i = text.index(start)
    j = text.index(stop, i)
    old = text[i:j]
    if "CGFloat scale = screen ? screen.nativeScale" not in old or "l.drawableSize = px; dm_fstep_settle();" not in old:
        raise ValueError("Unrecognized Metal drawable layout")
    body = '''- (void)layoutSubviews {   // NX2Apple generic runtime kit: cap the presentation surface
    [super layoutSubviews];
    CAMetalLayer *l = (CAMetalLayer *)self.layer;
    UIScreen *screen = self.window.windowScene.screen;
    CGFloat native = screen ? screen.nativeScale : MAX(self.traitCollection.displayScale, 1);
    NSProcessInfo *info = NSProcessInfo.processInfo;
    const char *requested = getenv("DM_OUTPUT_SCALE");
    const char *choice = requested && *requested ? requested : DM_RUNTIME_DEFAULT_OUTPUT_SCALE;
    dm_presentation_plan p = dm_plan_presentation(self.bounds.size.width, self.bounds.size.height,
        native, self.maxPixelWidth, choice, info.physicalMemory, (int)info.thermalState, info.lowPowerModeEnabled);
    if (!p.width || !p.height) return;
    if (fabs(self.contentScaleFactor - p.scale) > 0.0001) self.contentScaleFactor = p.scale;
    if (fabs(l.contentsScale - p.scale) > 0.0001) l.contentsScale = p.scale;
    screen_refresh();
    CGSize px = CGSizeMake(p.width, p.height);
    if (!CGSizeEqualToSize(l.drawableSize, px)) {
        l.drawableSize = px; dm_fstep_settle();
        LOG("runtime output cap=%u actual=%.0fx%.0f", p.effective_cap, l.drawableSize.width, l.drawableSize.height);
    }'''
    text = text[:i] + body + text[j:]
    live = '''    if (!strcmp(env, "DM_OUTPUT_SCALE")) {
        if (value) { setenv(env, value, 1); [g_root.game setNeedsLayout]; }
        return true;
    }
    if (!strcmp(env, "DM_TOUCH_THEME") || !strcmp(env, "DM_TOUCH_OPACITY") ||
        !strcmp(env, "DM_CAMERA_AREA") || !strcmp(env, "DM_CAMERA_GAIN") ||
        !strcmp(env, "DM_CAMERA_INVERT_X") || !strcmp(env, "DM_CAMERA_INVERT_Y")) {
        if (value) { setenv(env, value, 1); dm_gamepad_runtime_style_changed(); }
        return true;
    }
'''
    anchor = "    if (!env || !g_root.game) return false;\n"
    text = one(text, anchor, anchor + live)
    # Keep the existing power observations and marshal UIKit layout to main.
    for old in (
        '(void)n; LOG("front end: thermal state → %d (%.0f s after launch)", dm_thermal_now(), (now_ns() - g_t0_ns) / 1e9);',
        '(void)n; LOG("front end: Low Power Mode → %s (%.0f s after launch)", dm_low_power_now() ? "on" : "off", (now_ns() - g_t0_ns) / 1e9); screen_refresh();',
    ):
        text = one(text, old, old + " dispatch_async(dispatch_get_main_queue(), ^{ [g_root.game setNeedsLayout]; });")
    return text


def patch_pad(text):
    text = one(text, '#import "DmGameMenu.h"', '#import "DmGameMenu.h"\n#import "RuntimeControlSkin.h"\n#import "RuntimeCameraSettings.h"')
    text = one(text, "    CAShapeLayer *_key[B_N]; CATextLayer *_label[B_N];   // one layer per key",
               "    CAShapeLayer *_key[B_N]; CATextLayer *_label[B_N];   // one layer per key\n"
               "    CALayer *_ember[B_N], *_emberRing, *_emberKnob; // artwork only\n"
               "    UIColor *_emberIdle, *_emberOn;")
    helpers = '''// Original art is attached to the native geometry, never to a second input overlay.
static NSString *const dm_skin_names[B_N] = {@"A",@"B",@"X",@"Y",@"LS",@"RS",@"L",@"R",
    @"ZL",@"ZR",@"PLUS",@"MINUS",@"DLEFT",@"DUP",@"DRIGHT",@"DDOWN"};
static CALayer *dm_art_layer(CAShapeLayer *owner) {
    CALayer *art = [CALayer layer];
    art.contentsGravity = kCAGravityResizeAspect;
    art.hidden = YES;
    [owner addSublayer:art];
    return art;
}
static BOOL dm_style_art(CAShapeLayer *owner, CALayer *art, CATextLayer *label,
                         NSString *slot, CGRect bounds, CGColorRef fallback) {
    UIImage *image = dm_active_skin_image(slot);
    BOOL has = image.CGImage != NULL;
    art.hidden = !has;
    art.contents = has ? (__bridge id)image.CGImage : nil;
    art.contentsScale = has ? image.scale : 1;
    art.frame = bounds;
    label.hidden = has;
    owner.opacity = dm_skin_opacity();
    owner.fillColor = has ? NULL : fallback;
    owner.strokeColor = has ? NULL : k_line.CGColor;
    owner.shadowOpacity = has ? 0 : 0.2;
    return has;
}
'''
    text = one(text, "static BOOL fullOnly(int b)", helpers + "static BOOL fullOnly(int b)")
    old = '''        for (int b = 0; b < B_N; b++) {
            _key[b] = shape(_controls);
            if (names[b]) _label[b] = label(_key[b], names[b]);   // the D-pad arms carry no label
        }'''
    new = '''        for (int b = 0; b < B_N; b++) {
            _key[b] = shape(_controls);
            if (names[b]) _label[b] = label(_key[b], names[b]);   // the D-pad arms carry no label
            _ember[b] = dm_art_layer(_key[b]);
        }
        _emberRing = dm_art_layer(_ring);
        _emberKnob = dm_art_layer(_knob);
        [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(dm_runtime_skin_changed:)
            name:@"RuntimeControlSkinChanged" object:nil];'''
    text = one(text, old, new)
    text = one(text, '- (BOOL)inRightArea:(CGPoint)p { CGRect b = _layout.controls; return p.x >= CGRectGetMaxX(b) - b.size.width * K_RSWIPE; }',
               '- (BOOL)inRightArea:(CGPoint)p { return dm_runtime_camera_hit(_layout.controls, p); }')
    anchor = "    BOOL changed = face != _faceBits || dpad != _dpadBits || btn != _btnBits;"
    text = one(text, anchor, "    dm_runtime_camera_apply(&ax[2], &ax[3]);   // only the virtual right stick\n" + anchor)
    old = '    [_menu setImage:[UIImage systemImageNamed:@"gearshape.fill" withConfiguration:[UIImageSymbolConfiguration configurationWithPointSize:13 * u weight:UIImageSymbolWeightSemibold]] forState:UIControlStateNormal];'
    new = '''    UIImage *menuArt = dm_active_skin_image(@"GEAR");
    if (menuArt.CGImage) {
        [_menu setImage:[menuArt imageWithRenderingMode:UIImageRenderingModeAlwaysOriginal] forState:UIControlStateNormal];
        _menu.imageView.contentMode = UIViewContentModeScaleAspectFit;
    } else {
    ''' + old.strip() + '''
    }
    _menu.imageView.alpha = dm_skin_opacity();'''
    text = one(text, old, new)
    anchor = "    in.frame = _knob.bounds; in.path = ip; CGPathRelease(ip);"
    text = one(text, anchor, anchor + '''
    BOOL carbon = [dm_skin_theme() isEqualToString:@"dark"];
    _emberIdle = carbon ? [UIColor colorWithWhite:0.08 alpha:0.7] : k_idle;
    _emberOn = carbon ? [UIColor colorWithWhite:0.85 alpha:0.8] : k_on;
    for (int b = 0; b < B_N; b++) if (_key[b].path)
        dm_style_art(_key[b], _ember[b], _label[b], dm_skin_names[b],
                     CGPathGetBoundingBox(_key[b].path), _emberIdle.CGColor);
    dm_style_art(_ring, _emberRing, nil, @"STICK_RING", CGPathGetBoundingBox(_ring.path),
                 carbon ? _emberIdle.CGColor : k_ringFill.CGColor);
    in.hidden = dm_style_art(_knob, _emberKnob, nil, @"STICK_KNOB", _knob.bounds, _emberIdle.CGColor);
''')
    anchor = "    if (g_hintShown && _hint.hidden) return;"
    text = one(text, anchor, "    if (dm_runtime_camera_area() != DM_CAMERA_RIGHT) { if (!_hint.hidden) [self hideHint]; return; }\n" + anchor)
    anchor = "- (void)safeAreaInsetsDidChange"
    text = one(text, anchor, '''- (void)dm_runtime_skin_changed:(NSNotification *)note {
    (void)note; dm_invalidate_control_skin(); [self setNeedsLayout];
}
''' + anchor)
    old = '''        _key[b].fillColor = (on ? k_on : k_idle).CGColor; _label[b].foregroundColor = (on ? k_textOn : k_text).CGColor; }'''
    new = '''        if (!_ember[b].hidden) _ember[b].opacity = on ? 0.70f : 1.0f;
        else { _key[b].fillColor = (on ? (_emberOn ?: k_on) : (_emberIdle ?: k_idle)).CGColor;
               _label[b].foregroundColor = (on ? k_textOn : k_text).CGColor; }
    }'''
    text = one(text, old, new)
    old = "    _knob.position = CGPointMake(h.x + o.x, h.y + o.y); _knob.fillColor = (_stick[0] ? k_on : k_idle).CGColor;"
    new = '''    _knob.position = CGPointMake(h.x + o.x, h.y + o.y);
    if (!_emberKnob.hidden) _emberKnob.opacity = _stick[0] ? 0.8f : 1.0f;
    else _knob.fillColor = (_stick[0] ? (_emberOn ?: k_on) : (_emberIdle ?: k_idle)).CGColor;'''
    text = one(text, old, new)
    anchor = "// ---- Physical controllers ----"
    text = one(text, anchor, '''// The existing gear menu is on the main thread. Changing camera parameters
// releases the current virtual touches before any new mapping takes effect.
void dm_gamepad_runtime_style_changed(void) {
    dm_invalidate_control_skin();
    [g_view reset];
    [g_view setNeedsLayout];
}

''' + anchor)
    return text



def patch_files_pad(text):
    """Add the Files-driven layout to the existing native touch publisher."""
    text = one(text, '#import "RuntimeCameraSettings.h"',
               '#import "RuntimeCameraSettings.h"\n#import "CustomButtonFiles.h"\n#import <ImageIO/ImageIO.h>')
    text = one(text, "@interface DmGamepad : UIView", "@interface DmGamepad : UIView\n- (const DmPadGeo *)geo;\n- (void)reset;")
    anchor = "    CAShapeLayer *_key[B_N]; CATextLayer *_label[B_N];   // one layer per key"
    text = one(text, anchor, anchor + """
    NSDictionary *_filesConfig, *_filesImages;
    CAShapeLayer *_filesDraw[B_N+2]; CATextLayer *_filesText[B_N+2];
    CALayer *_filesArt[B_N+2];""")
    anchor = "- (instancetype)initWithFrame:(CGRect)f {"
    text = one(text, anchor, '#include "CustomTouchOverlay.inc"\n\n' + anchor)
    anchor = "        [self applyLayout];\n        NSNotificationCenter *nc = NSNotificationCenter.defaultCenter;"
    text = one(text, anchor, anchor + """
        [self dm_files_reload:nil];
        [nc addObserver:self selector:@selector(dm_files_reload:) name:@"NX2AppleReloadCustomButtons" object:nil];
        [nc addObserver:self selector:@selector(dm_files_reload:) name:UIApplicationDidBecomeActiveNotification object:nil];""")
    text = one(text, "- (CGPoint)stickCentre:(int)i { return i ? _rCentre : self.stickHome; }",
               "- (CGPoint)stickCentre:(int)i { return [self dm_files_active] ? [self dm_files_center:B_N+i] : (i ? _rCentre : self.stickHome); }")
    text = one(text, "- (CGFloat)stickR:(int)i { return i ? K_RSTICK_R * self.u : self.geo->stickR; }",
               "- (CGFloat)stickR:(int)i { return [self dm_files_active] ? [self dm_files_rect:B_N+i].size.width/2 : (i ? K_RSTICK_R * self.u : self.geo->stickR); }")
    anchor = "    return dm_pad_menu_takes(self.geo, _full, _layout.separated, p);"
    text = one(text, anchor, "    if ([self dm_files_active]) return YES; // keep the system gear reachable\n" + anchor)
    anchor = "    if (dm_pad_hit(self.geo, _full, _layout.separated, _tap, !_stick[0], p).kind != DM_PAD_HIT_NONE) return YES;"
    text = one(text, anchor, "    if ([self dm_files_active]) return [self dm_files_hit:p]>=0;\n" + anchor)
    anchor = "        DmPadHit hit = dm_pad_hit(self.geo, _full, _layout.separated, _tap, !_stick[0], p);"
    text = one(text, anchor, """        if ([self dm_files_active]) {
            int b=[self dm_files_hit:p];
            if (b>=0 && b<B_N) {
                [_owner setObject:@(C_BTN | (uint64_t)b << 8) forKey:t];
            } else if (b>=B_N) {
                int i=b-B_N;
                [_owner setObject:@(C_STICK | (uint64_t)i << 8) forKey:t];
                _stick[i]=t; _stickNow[i]=p;
            } else game |= [self gameBegin:t];
            continue;
        }
""" + anchor)
    text = one(text, "if (d > R) _rCentre = CGPointMake", "if (d > R && ![self dm_files_active]) _rCentre = CGPointMake")
    anchor = "- (void)placeHint {"
    text = one(text, anchor, anchor + "\n    if ([self dm_files_active]) { [self hideHint]; return; }")
    # Insert at the end of the existing refresh transaction (not per-frame file IO).
    anchor = "    else _knob.fillColor = (_stick[0] ? (_emberOn ?: k_on) : (_emberIdle ?: k_idle)).CGColor;"
    text = one(text, anchor, anchor + "\n    [self dm_files_render];")
    return text


def menu_source(text, performance, theme):
    text = one(text, "import UIKit\n", "import UIKit\nimport ImageIO\nimport UniformTypeIdentifiers\n")
    anchor = '    items.append(Unmanaged<UIMenu>.fromOpaque(dm_quit_menu()).takeRetainedValue())'
    text = one(text, anchor, '''    // The shared shell's payload has an explicit allowlist. These additional
    // choices reuse the same per-game persistence and env.txt lock behavior.
    if gameMenuModel == nil {
        let runtime = runtimeKitRows()
        if !runtime.isEmpty { items.append(UIMenu(title: "Runtime controls and graphics", children: runtime)) }
    }
    items.append(RuntimeControlSkinPicker.shared.makeMenu())
    items.append(UIAction(title: "Reload custom buttons") { _ in
        NotificationCenter.default.post(name: Notification.Name("NX2AppleReloadCustomButtons"), object: nil)
    })
''' + anchor)
    generated = ['\nprivate func runtimeKitRows() -> [UIMenuElement] {',
                 '    let shell = currentShellMenu() ?? ShellMenuPayload(suiteName: "", items: [])',
                 '    let fixed = Set((getenv("DM_ENV_FILE_KEYS").map { String(cString: $0) } ?? "").split(separator: " ").map(String.init))',
                 '    let definitions: [ShellMenuItem] = [']
    for var, label, default, _, options, _ in rows(performance, theme):
        values = json.dumps(options) if options else "nil"
        kind = "choice" if options else "toggle"
        generated.append(f'        .init(env: "{var}", kind: "{kind}", label: {json.dumps(label)}, effectiveDefault: "{default}", onValue: nil, offValue: nil, options: {values}),')
    generated += ['    ]', '    return definitions.filter { dm_setting_live($0.env, nil) }',
                  '        .map { shellMenuRow(shell, $0, fixed: fixed) }', '}', '']
    picker = (HERE / "src/RuntimeControlSkinPicker.swift").read_text()
    prefix = "import UIKit\nimport ImageIO\nimport UniformTypeIdentifiers\n"
    if not picker.startswith(prefix):
        raise ValueError("Unexpected PNG picker imports")
    return text + "\n".join(generated) + "\n" + picker[len(prefix):]


def prepare(engine, performance, theme):
    if performance not in PERFORMANCE or theme not in dict(THEMES):
        raise ValueError("Unknown runtime performance preset or artwork theme")
    src = engine / "dm/ios/Sources"
    settings = engine / "dm/games/settings.tsv"
    front, pad, menu = [src / f for f in ("front_ios.m", "DmGamepad.m", "GameMenu.swift")]
    front_text, pad_text, menu_text = [p.read_text() for p in (front, pad, menu)]
    if MARKER in front_text or "dm_runtime_camera_apply(" in pad_text or "runtimeKitRows()" in menu_text:
        raise ValueError("Runtime kit already applied. Sync a fresh engine before installing.")
    # Compute and check every modification and original PNG before any write.
    modified = {front: patch_front(front_text), pad: patch_files_pad(patch_pad(pad_text)),
                menu: menu_source(menu_text, performance, theme),
                settings: settings_table(settings.read_text(), performance, theme)}
    added = {src / name: (HERE / "src" / name).read_text()
             for name in ("RuntimeControlSkin.h", "RuntimeCameraSettings.h", "presentation_policy.h", "camera_policy.h")}
    added[src / "CustomButtonFiles.h"] = (ROOT / "frontend-ios/Shell/App/CustomButtonFiles.h").read_text()
    added[src / "CustomTouchOverlay.inc"] = (HERE / "src/CustomTouchOverlay.inc").read_text()
    added[src / "EmberTouchSkinAssets.h"] = artwork_header()
    added[src / "runtime_kit_defaults.h"] = (
        '#pragma once\n#define DM_RUNTIME_DEFAULT_OUTPUT_SCALE "' + PERFORMANCE[performance][0] + '"\n'
        '#define DM_RUNTIME_DEFAULT_THEME_NS @"' + theme + '"\n')
    if any(path.exists() for path in added):
        raise ValueError("Runtime kit would overwrite an existing engine header")
    return {**modified, **added}


def install(engine, performance, theme):
    files = prepare(engine, performance, theme)
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    print(f"Installed original artwork ({len(ARTWORK)} packs), native touch camera and presentation policy: {theme}, {performance}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=ROOT / "engine")
    parser.add_argument("--performance", choices=PERFORMANCE, default="automatic")
    parser.add_argument("--theme", choices=dict(THEMES), default="ember")
    args = parser.parse_args()
    try:
        install(args.engine, args.performance, args.theme)
    except (OSError, ValueError) as error:
        parser.exit(1, f"iOS runtime kit: {error}\n")


if __name__ == "__main__":
    main()
