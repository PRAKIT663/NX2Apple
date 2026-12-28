#!/usr/bin/env python3
"""app.py <engine> [--activation]: what the Mortal Kombat 1 app has beyond the shared menu, touch and skin patches (menu.py and naruto-skin's files_skin.py run first). Only the engine checkout of
this build is changed, never the shared patches. Every place must be found exactly as expected, or the build stops.

  output    "Automatic" starts at 480 lines up to the iPhone 15 Plus and at 540 from the iPhone 15 Pro on, 480 while the phone is hot or saves power
  touch     buttons can be removed and put back in the editor; the arrangement is read from and kept in Documents/custom_buttons/layout.json
  gate      MK1Activation.h before the launcher"""
import shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Source:
    def __init__(self, path): self.path = path; self.text = path.read_text(encoding='utf-8')
    def swap(self, old, new, n=1):
        found = self.text.count(old)
        if found != n: raise SystemExit(f'::error::{self.path.name}: expected {n} of {old.strip()[:80]!r}, found {found}')
        self.text = self.text.replace(old, new)
    def after(self, old, new): self.swap(old, old + new)
    def save(self): self.path.write_text(self.text, encoding='utf-8')


def output(engine):
    s = Source(engine / 'dm/ios/Sources/front_ios.m')
    s.swap('''        cap = device.lowPowerModeEnabled || device.thermalState >= NSProcessInfoThermalStateSerious ? 480 : 540;
''', '''        cap = device.lowPowerModeEnabled || device.thermalState >= NSProcessInfoThermalStateSerious ? 480 : mk1_lines();
''')
    s.after('static void front_ios_notify_ask(void);\n', '''#include <sys/utsname.h>
// The lines "Automatic" starts with: iPhone16,1 is the iPhone 15 Pro, the first that gets 540; the iPhone 15 and 15 Plus (iPhone15,4 and 15,5) and everything before get 480
static int mk1_lines_for(const char *machine) {
    int major = 0;
    return sscanf(machine, "iPhone%d,", &major) == 1 && major < 16 ? 480 : 540;
}
static int mk1_lines(void) {
    static int lines; struct utsname u;
    if (!lines) lines = uname(&u) ? 480 : mk1_lines_for(u.machine);
    return lines;
}
''')
    s.save()


def touch(engine):
    s = Source(engine / 'dm/ios/Sources/DmGamepad.m')
    s.after('    BOOL _gSet[G_N]; CGPoint _gPos[G_N]; CGFloat _gScale[G_N];', ' BOOL _gOff[G_N], _mkFileRead;')
    # kept with the arrangement: "hidden", the names of the removed buttons
    s.swap('for (int g = 0; g < G_N; g++) { _gSet[g] = NO; _gScale[g] = 1; }', 'for (int g = 0; g < G_N; g++) { _gSet[g] = NO; _gScale[g] = 1; _gOff[g] = NO; }', 2)
    s.after('''        if (k >= 0.5 && k <= 2) _gScale[g] = k;
    }
''', '''    NSArray *off = d[@"hidden"];
    if ([off isKindOfClass:NSArray.class]) for (int g = 0; g < G_N; g++) _gOff[g] = [self mkRemovable:g] && [off containsObject:k_group_names[g]];
''')
    s.after('''        d[k_group_names[g]] = [NSString stringWithFormat:@"%.4f,%.4f,%.3f", _gSet[g] ? _gPos[g].x : -9, _gSet[g] ? _gPos[g].y : -9, _gScale[g]];
''', '''    NSMutableArray *off = [NSMutableArray array];
    for (int g = 0; g < G_N; g++) if (_gOff[g]) [off addObject:k_group_names[g]];
    if (off.count) d[@"hidden"] = off;
''')
    s.swap('- (BOOL)groupShown:(int)g { return g != G_FACE', '''// The left stick stays: without it nothing in the game can be reached by touch
- (BOOL)mkRemovable:(int)g { return g != G_STICK && g != G_FACE && g != G_LSHOULDER && g != G_RSHOULDER; }
- (BOOL)mkGone:(int)b { [self groupEnsure]; return _gOff[b >= B_A && b <= B_Y ? G_A + b : groupOf(b)]; }
- (void)mkRemoveSelected {
    if (_sel < 0 || ![self mkRemovable:_sel]) { [self padFileError:_sel < 0 ? @"แตะเลือกปุ่มที่จะลบก่อน" : @"ลบสติ๊กซ้ายไม่ได้"]; return; }
    [self groupEnsure]; _gOff[_sel] = YES; _sel = -1;
    [self groupSave]; [self applyLayout]; [self editSync];
}
- (void)mkPutBack:(int)g {
    [self groupEnsure]; if (g < 0 || g >= G_N) return;
    _gOff[g] = NO; _sel = [self groupShown:g] ? g : -1;
    [self groupSave]; [self applyLayout]; [self editSync];
}
- (NSArray<UIMenuElement *> *)mkButtonItems {
    __weak DmGamepad *w = self; NSMutableArray *items = [NSMutableArray array];
    [items addObject:[UIAction actionWithTitle:@"ลบปุ่มที่เลือก" image:nil identifier:nil handler:^(UIAction *a) { [w mkRemoveSelected]; }]];
    for (int g = 0; g < G_N; g++) if (_gOff[g])
        [items addObject:[UIAction actionWithTitle:[@"เพิ่มปุ่ม " stringByAppendingString:k_group_names[g].uppercaseString] image:nil identifier:nil handler:^(UIAction *a) { [w mkPutBack:g]; }]];
    return items;
}
// Documents/custom_buttons/layout.json: written when the editor closes; read at the start when it is another file than the one written or read last (put there in the Files app, or sent by someone)
- (NSURL *)mkLayoutFile {
    return [[NSFileManager.defaultManager URLsForDirectory:NSDocumentDirectory inDomains:NSUserDomainMask].firstObject URLByAppendingPathComponent:@"custom_buttons/layout.json"];
}
- (void)mkRemember:(NSData *)bytes { [NSUserDefaults.standardUserDefaults setObject:bytes forKey:@"MK1LayoutFile"]; }
- (NSData *)mkLayoutBytes {
    [self groupEnsure];
    NSMutableDictionary *groups = [[NSUserDefaults.standardUserDefaults dictionaryForKey:self.groupKey] mutableCopy] ?: [NSMutableDictionary dictionary];
    NSArray *hidden = groups[@"hidden"] ?: @[]; [groups removeObjectForKey:@"hidden"];
    return [NSJSONSerialization dataWithJSONObject:@{@"format": @"naruto-pad-v1", @"groups": groups, @"hidden": hidden, @"opacity": @(_opacity), @"floating": @(_floating)}
                                           options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:nil];
}
- (void)mkWriteLayout {
    NSData *bytes = [self mkLayoutBytes];
    if (bytes && [bytes writeToURL:self.mkLayoutFile atomically:YES]) [self mkRemember:bytes];
}
- (void)mkReadLayout {
    if (_mkFileRead || !_full || self.bounds.size.width <= self.bounds.size.height || saved_choices_ignored()) return;   // the file is the landscape 3D arrangement's, the one the game is played with
    _mkFileRead = YES;
    NSNumber *size = nil; NSURL *url = self.mkLayoutFile;
    if (![url getResourceValue:&size forKey:NSURLFileSizeKey error:nil] || size.unsignedLongLongValue > 64 * 1024) return;
    NSData *bytes = [NSData dataWithContentsOfURL:url];
    if (!bytes.length || [bytes isEqual:[NSUserDefaults.standardUserDefaults dataForKey:@"MK1LayoutFile"]]) return;
    BOOL ok = [self importPadLayout:bytes];
    if (ok) [self applyLayout];
    [self mkRemember:bytes];   // a bad file is named once in the log, not at every start
    LOG("front end: custom_buttons/layout.json %s", ok ? "applied" : "is not a button arrangement and was left alone");
}
- (BOOL)groupShown:(int)g { return !_gOff[g] && g != G_FACE''')
    # drawn, touched and kept clear of the menu button only while there
    s.swap('_key[b].hidden = _tap || (fullOnly(b) && !_full);', '_key[b].hidden = _tap || (fullOnly(b) && !_full) || [self mkGone:b];')
    s.swap('''    _skinCross.hidden = _tap || !_full;
''', '''    _skinCross.hidden = _tap || !_full || _gOff[G_DPAD];
''')
    s.swap('        if (fullOnly(b) && !_full) continue;\n', '        if ((fullOnly(b) && !_full) || [self mkGone:b]) continue;\n', 2)
    s.swap('if (_full && dist(p, self.dpadCenter)', 'if (_full && !_gOff[G_DPAD] && dist(p, self.dpadCenter)', 2)
    s.swap('if (_full) { CGFloat d = dist(p, self.dpadCenter)', 'if (_full && !_gOff[G_DPAD]) { CGFloat d = dist(p, self.dpadCenter)')
    s.swap('for (int b = B_A; b <= B_Y; b++) if (dist(p, [self facePos:b])', 'for (int b = B_A; b <= B_Y; b++) if (![self mkGone:b] && dist(p, [self facePos:b])', 2)
    s.swap('''    for (int b = B_A; b <= B_Y; b++) {
        CGPoint c = [self facePos:b];
        best = MIN''', '''    for (int b = B_A; b <= B_Y; b++) {
        if ([self mkGone:b]) continue;
        CGPoint c = [self facePos:b];
        best = MIN''')
    # the editor
    s.swap('''    UIStackView *top = [[UIStackView alloc] initWithArrangedSubviews:@[title, files, _layoutSeg]];''', '''    UIButton *keys = [UIButton buttonWithType:UIButtonTypeSystem];
    [keys setTitle:@"เพิ่ม/ลบปุ่ม" forState:UIControlStateNormal];
    keys.showsMenuAsPrimaryAction = YES;
    keys.menu = [UIMenu menuWithChildren:@[[UIDeferredMenuElement elementWithUncachedProvider:^(void (^done)(NSArray<UIMenuElement *> *)) { done([w mkButtonItems] ?: @[]); }]]];
    UIStackView *top = [[UIStackView alloc] initWithArrangedSubviews:@[title, keys, files, _layoutSeg]];''')
    s.swap('''    [self groupSave]; [self setNeedsLayout];
    LOG("front end: touch controls saved''', '''    [self groupSave]; if (_full && self.bounds.size.width > self.bounds.size.height) [self mkWriteLayout];
    [self setNeedsLayout];
    LOG("front end: touch controls saved''')
    s.swap('''    if (self.padLayout != _editUndoLayout) [self setPadLayout:_editUndoLayout];
''', '''    if (self.padLayout != _editUndoLayout) [self setPadLayout:_editUndoLayout];
    [self groupEnsure]; [self applyLayout];
''')
    s.swap('''    _sel = -1; [self groupSave]; [self editSync];
}''', '''    _sel = -1; [self groupSave]; [self applyLayout]; [self editSync];
}''')
    s.swap('''    [super layoutSubviews];
    orient_update(self);
''', '''    [super layoutSubviews];
    orient_update(self);
    [self mkReadLayout]; [self applyLayout];   // each arrangement (2D, 3D, upright) has its own removed buttons
''')
    s.save()
    s = Source(engine / 'dm/ios/Sources/NarutoPadFiles.inc')
    # the arrangement's file
    s.swap('''    if (![groups isKindOfClass:NSDictionary.class] || groups.count > G_N ||''', '''    NSArray *hidden = payload[@"hidden"] ?: @[];
    if (![hidden isKindOfClass:NSArray.class] || hidden.count > G_N) return NO;
    for (id name in hidden) if (![name isKindOfClass:NSString.class]) return NO;
    if (![groups isKindOfClass:NSDictionary.class] || groups.count > G_N ||''')
    s.swap('''    [prefs setObject:groups forKey:self.groupKey];
''', '''    NSMutableDictionary *kept = [groups mutableCopy];
    if (hidden.count) kept[@"hidden"] = hidden;
    [prefs setObject:kept forKey:self.groupKey];
''')
    s.swap('''    NSDictionary *groups = [NSUserDefaults.standardUserDefaults dictionaryForKey:self.groupKey] ?: @{};
    NSDictionary *payload = @{@"format": @"naruto-pad-v1", @"groups": groups, @"opacity": @(_opacity), @"floating": @(_floating)};
    NSData *bytes = [NSJSONSerialization dataWithJSONObject:payload options:NSJSONWritingPrettyPrinted | NSJSONWritingSortedKeys error:nil];
''', '''    NSData *bytes = [self mkLayoutBytes];
''')
    s.swap('''URLByAppendingPathComponent:@"Naruto-controls.json"];''', '''URLByAppendingPathComponent:@"layout.json"];''')
    s.swap('''ไฟล์นี้มีรูปแบบไม่ตรงกับผังปุ่มของ Naruto''', '''ไฟล์นี้ไม่ใช่ผังปุ่ม''')
    s.save()


GATE = '''    MK1Activation *activation = [MK1Activation new];
    __weak SceneDelegate *sceneDelegate = self;
    activation.onAllowed = ^{
        SceneDelegate *delegate = sceneDelegate;
        if (!delegate) return;
        delegate.window.rootViewController = front_ios_root();
        front_ios_focus_event(UIApplication.sharedApplication.applicationState == UIApplicationStateActive ? 3 : 0);
    };
    self.window.rootViewController = activation;
'''


def gate(engine):
    s = Source(engine / 'dm/ios/Sources/main.m'); at = '@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>'
    s.swap(at, '#import "MK1Activation.h"\n\n' + at); s.swap('    self.window.rootViewController = front_ios_root();\n', GATE); s.save()
    shutil.copyfile(HERE / 'MK1Activation.h', engine / 'dm/ios/Sources/MK1Activation.h')


if __name__ == '__main__':
    engine = Path(sys.argv[1]).resolve(); output(engine); touch(engine)
    if '--activation' in sys.argv[2:]: gate(engine)
    print('Mortal Kombat 1 app:', 'output, touch' + (', activation' if '--activation' in sys.argv[2:] else ''))
