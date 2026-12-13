"""Install the Files controller in a disposable Generic IPA Builder checkout."""
import argparse
from pathlib import Path
from shutil import copyfile

HERE = Path(__file__).resolve().parent


def once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f"Expected one iOS anchor {anchor!r}, found {text.count(anchor)}")
    return text.replace(anchor, replacement, 1)


def install_pad(text):
    # Fail before downloading game inputs if an upstream input contract changes.
    enum = "B_A = 0, B_B, B_X, B_Y, B_LS, B_RS, B_L, B_R, B_ZL, B_ZR, B_PLUS, B_MINUS, B_LEFT, B_UP, B_RIGHT, B_DOWN, B_N"
    if enum not in text or "NXButtonFiles" in text:
        raise ValueError("Unexpected or already patched DmGamepad")
    for method in ("leftStickOn", "rightStickOn", "stickClicksOn", "dpadOn"):
        if f"- (BOOL){method} " not in text:
            raise ValueError(f"Missing visibility method {method}")

    def after(anchor, code):
        nonlocal text
        text = once(text, anchor, anchor + code)

    after('#import <UIKit/UIKit.h>', '\n#import "NXButtonFiles.h"')
    after('@interface DmGamepad : UIView', """
- (void)nxReload:(NSNotification *)note;
- (BOOL)nxVisible:(int)b;
- (int)nxHit:(CGPoint)p;
- (BOOL)nxBegin:(UITouch *)touch point:(CGPoint)p;""")
    after('@implementation DmGamepad {', """
    NXButtonFiles *_nxFiles;
    CALayer *_nxArt[NXCount];
    CAShapeLayer *_nxRing[2], *_nxKnob[2];""")
    active = "_nxFiles != nil" + (" && !_editing" if "BOOL _editing;" in text else "")
    text = once(text, '- (instancetype)initWithFrame:(CGRect)f {',
                '- (BOOL)nxActive { return ' + active + '; }\n- (instancetype)initWithFrame:(CGRect)f {')
    after('        NSNotificationCenter *nc = NSNotificationCenter.defaultCenter;', """
        [self nxReload:nil];
        [nc addObserver:self selector:@selector(nxReload:) name:UISceneWillEnterForegroundNotification object:nil];""")
    # Insert after the native shape helpers. No fork source is vendored.
    text = once(text, '- (void)layoutSubviews {', '#include "NXGamepad.inc"\n\n- (void)layoutSubviews {')
    after('in.frame = _knob.bounds; in.path = ip; CGPathRelease(ip);', '\n    [self nxPlaceControls];')
    text = once(text, 'BOOL stick = _stick[0] != nil;', 'BOOL stick = _stick[0] != nil || (self.nxActive && _stick[1]);')
    anchor = '_knob.position = CGPointMake(h.x + o.x, h.y + o.y);'
    after(anchor, '\n    [self nxRefresh:all];')
    after('- (CGFloat)stickR:(int)i {', ' if (self.nxActive) return MAX(1, _nxFiles->target[B_N+i].r);')
    after('- (CGPoint)stickCentre:(int)i {', """
    if (self.nxActive) {
        NXTarget t = _nxFiles->target[B_N+i];
        return CGPointMake(t.x, t.y);
    }
   """)
    after('- (uint64_t)faceAt:(CGPoint)p {', '\n    if (self.nxActive) return nxCluster(_nxFiles->target, p.x, p.y, NX_A);')
    after('- (uint64_t)dpadAt:(CGPoint)p {', '\n    if (self.nxActive) return nxCluster(_nxFiles->target, p.x, p.y, NX_Dpad_Left);')
    after('if (_layout.separated && !CGRectContainsPoint(_layout.controls, p)) { game |= [self gameBegin:t]; continue; }',
          '\n        if (self.nxActive && !_tap) { game |= [self nxBegin:t point:p]; continue; }')
    after('else if (c == C_STICK) { _stickNow[v >> 8] = p;', '\n            if (self.nxActive) continue;')
    after('- (BOOL)controlAt:(CGPoint)p {', """
    if (self.nxActive) return CGRectContainsPoint(_layout.controls, p) && [self nxHit:p] >= 0;""")
    after('- (BOOL)menuPositionLeavesControlsFree:(CGPoint)p {', """
    if (self.nxActive) {
        for (int b = 0; b < NXCount; ++b) {
            NXTarget t = _nxFiles->target[b];
            if ([self nxVisible:b] && hypot(p.x-t.x, p.y-t.y) < t.r + self.menuHitRadius) return NO;
        }
        return YES;
    }""")
    after('if (distance > radius) return NO;', """
    if (self.nxActive) {
        int b = [self nxHit:p];
        return b < 0 || distance / radius <= nxDistance(_nxFiles->target[b], p.x, p.y);
    }""")
    after('_controls.frame = self.layer.bounds;', '\n    if (self.nxActive) [_nxFiles fit:self.safe];')
    return text


def install(root, shell):
    folder = root / ('frontend-ios/Shell/App' if shell else 'dm/ios/Sources')
    project = folder.parent / ('project-shell.yml' if shell else 'project.yml')
    plist = project.read_text()
    for key in ('UIFileSharingEnabled', 'LSSupportsOpeningDocumentsInPlace'):
        if key + ': true' not in plist:
            raise ValueError(f"Files access requires {key}")
    main = folder / ('ShellMain.m' if shell else 'main.m')
    source = main.read_text()
    if 'nxPrepareButtonFiles' in source:
        raise ValueError('Files overlay already installed')
    if 'sdk: ImageIO.framework' not in plist:
        plist = once(plist, '    dependencies:\n', '    dependencies:\n      - sdk: ImageIO.framework\n')
    startup = 'int main(int argc, char **argv) {'
    declaration = '#import "NXPreview.h"' if shell else 'extern void nxPrepareButtonFiles(void);'
    source = once(source, '#import <UIKit/UIKit.h>', '#import <UIKit/UIKit.h>\n' + declaration)
    source = once(source, startup, startup + '\n    @autoreleasepool { nxPrepareButtonFiles(); }')
    if shell:
        marker = '[self.window makeKeyAndVisible];'
        source = once(source, marker, marker + '\n    nxInstallPreview(g_library_vc);')
    else:
        pad = folder / 'DmGamepad.m'
        pad.write_text(install_pad(pad.read_text()))
    project.write_text(plist)
    main.write_text(source)
    for name in ('NXButtonFiles.h', 'NXButtonGeometry.h', 'NXPreview.h' if shell else 'NXGamepad.inc'):
        copyfile(HERE / name, folder / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--shell', action='store_true')
    args = parser.parse_args()
    install(args.root, args.shell)
