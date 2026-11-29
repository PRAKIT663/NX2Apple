"""Install the Ice Age touch skin into an NxNative iOS checkout."""
from pathlib import Path
import shutil
import sys

ios = Path(sys.argv[1]) / "dm/ios"
gamepad = ios / "Sources/DmGamepad.m"
project = ios / "project.yml"


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise SystemExit(f"Expected one match for {old!r}")
    return source.replace(old, new)


code = gamepad.read_text()
code = replace_once(code, "    CALayer *_controls;", "    CALayer *_iceIcons[B_N];\n    CALayer *_controls;")
anchor = "            _key[b] = shape(_controls);"
code = replace_once(code, anchor, anchor + '''
            if (!strcmp(DM_GAME_ID, "01004E5007E92000")) {
                static NSString *const names[B_N] = {
                    [B_A] = @"interact", [B_B] = @"jump", [B_X] = @"roll", [B_Y] = @"attack",
                    [B_UP] = @"up", [B_RIGHT] = @"right", [B_DOWN] = @"down", [B_LEFT] = @"left",
                };
                NSString *path = names[b] ? [NSBundle.mainBundle pathForResource:names[b]
                                                        ofType:@"png" inDirectory:@"IceTouch"] : nil;
                UIImage *image = path ? [UIImage imageWithContentsOfFile:path] : nil;
                if (image.CGImage) {
                    CALayer *icon = [CALayer layer];
                    icon.contents = (__bridge id)image.CGImage;
                    icon.contentsGravity = kCAGravityResizeAspect;
                    [_key[b] addSublayer:icon];
                    _iceIcons[b] = icon;
                }
            }''')
anchor = '    CGFloat mr = K_MENU_R * u; CGPoint mc = self.menuCenter;'
code = replace_once(code, anchor, '''    for (int b = B_A; b <= B_Y; b++) {
        if (!_iceIcons[b]) continue;
        CGPoint c = [self facePos:b];
        CGFloat r = self.faceR;
        _iceIcons[b].frame = CGRectMake(c.x - r, c.y - r, 2 * r, 2 * r);
        placeLabel(_label[b], CGPointMake(c.x, c.y + r * 0.73), 9 * u);
    }
    for (int i = 0; i < 4; i++) {
        CGPoint c = self.dpadCenter;
        CGFloat angle = arms[i].angle;
        CGFloat offset = (self.dpadR + K_ARM_IN * u) / 2;
        CGFloat width = 18 * u;
        _iceIcons[arms[i].b].frame = CGRectMake(c.x + sin(angle) * offset - width / 2,
                                                c.y - cos(angle) * offset - width / 2,
                                                width, width);
    }
''' + anchor)
yml = project.read_text()
yml = replace_once(yml, "      - path: Gen/embed.S", """      - path: IceTouch
        type: folder
        buildPhase: resources
      - path: Gen/embed.S""")
shutil.copytree(Path(__file__).with_name("images"), ios / "IceTouch", dirs_exist_ok=True)
gamepad.write_text(code)
project.write_text(yml)
