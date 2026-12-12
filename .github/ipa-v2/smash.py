"""Integrate Smash activation and the landscape touch preset into the pinned build."""
import pathlib
import plistlib
import shutil
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
GAME = "smash-ultimate"
EXPECTED = dict(title="01006A800016E000", size="17600938983", index="4e3bab6a021d153e")

def edit(path, pairs):
    text = path.read_text()
    for before, after in pairs:
        if text.count(before) != 1:
            raise ValueError(f"Unexpected source in {path.name}: {before[:48]}")
        text = text.replace(before, after)
    path.write_text(text)

def install(root):
    ios = root / "dm/ios"
    src = ios / "Sources"
    entry = '    self.window.rootViewController = front_ios_root();'
    guard = '''    SmashActivation *activation = [SmashActivation new];
    __weak SceneDelegate *owner = self;
    activation.onAllowed = ^{
        SceneDelegate *delegate = owner;
        if (!delegate || ![delegate.window.rootViewController isKindOfClass:SmashActivation.class]) return;
        delegate.window.rootViewController = front_ios_root();
        front_ios_focus_event(UIApplication.sharedApplication.applicationState == UIApplicationStateActive ? 3 : 0);
    };
    self.window.rootViewController = activation;'''
    marker = '@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>'
    edit(src / "main.m", [(marker, '#import "SmashActivation.h"\n'+marker), (entry, guard)])
    shutil.copyfile(HERE / "SmashActivation.h", src / "SmashActivation.h")
    edit(ios / "project.yml", [('      - sdk: Photos.framework','      - sdk: Photos.framework\n      - sdk: Security.framework')])
    # Keep user choices. The built-in layout now uses the new anchors after Reset too.
    edit(src / "DmGamepad.m", [
        ('smashAnchorX:.83 y:.53','smashAnchorX:.864 y:.59'),
        ('smashAnchorX:.16 y:.59','smashAnchorX:.13 y:.62'),
        ('smashAnchorX:.25 y:.84','smashAnchorX:.32 y:.82'),
        ('B_ZL ? .11 : b == B_L ? .22 : b == B_R ? .78 : .89) y:.13',
         'B_ZL ? .085 : b == B_L ? .195 : b == B_R ? .805 : .915) y:.17'),
        ('_opacity = 1; _sel = -1;', '''_opacity = 0.75; _sel = -1;
        if (!_ignoreSaved) {
            NSUserDefaults *prefs = NSUserDefaults.standardUserDefaults;
            if (![prefs boolForKey:@"SmashPresetInstalledV2"]) {
                if (![prefs objectForKey:k_show_key] && ![prefs objectForKey:k_arrangement_keys(1)])
                    [prefs setObject:@[@1,@1,@1,@0] forKey:k_show_key];
                [prefs setBool:YES forKey:@"SmashPresetInstalledV2"];
            }
        }'''),
        ('_gSet[g] = NO; _gScale[g] = 1; }\n    if (saved_choices_ignored()) return;',
         '_gSet[g] = NO; _gScale[g] = [self smashDefaultScale:g]; }\n    if (saved_choices_ignored()) return;'),
        ('_gSet[g] = NO; _gScale[g] = 1; }\n    _sel = -1;', '_gSet[g] = NO; _gScale[g] = [self smashDefaultScale:g]; }\n    _sel = -1;'),
        ('- (void)groupLoad {','''- (CGFloat)smashDefaultScale:(int)g {
    if (!self.smashLandscape) return 1;
    if (g == G_FACE) return 1.15;
    if (g == G_DPAD) return 0.85;
    return (g == G_LSHOULDER || g == G_RSHOULDER) ? 1.05 : 1;
}
- (void)groupLoad {'''),
        ('fabs(_gScale[g] - 1) > 1e-3','fabs(_gScale[g] - [self smashDefaultScale:g]) > 1e-3')
    ])

def verify(ipa):
    with zipfile.ZipFile(ipa) as z:
        names = [n for n in z.namelist() if n.endswith('.app/romfs.id')]
        if len(names) != 1:
            raise ValueError('Missing or ambiguous external RomFS identifier')
        parts = z.read(names[0]).decode().split()
        if not parts or parts[0] != 'DMROMFSID1' or not EXPECTED.items() <= dict(p.split('=',1) for p in parts[1:]).items():
            raise ValueError('The existing Thai RomFS would not match this app')
        base = names[0].rsplit('/',1)[0] + '/'
        if any(n.lower().endswith('/romfs.img') for n in z.namelist()):
            raise ValueError('Only a separate RomFS is allowed')
        binary = base + plistlib.loads(z.read(base + 'Info.plist'))['CFBundleExecutable']
        markers = [b'SmashActivation', GAME.encode(), b'SmashPresetInstalledV2', b'workers.dev', b'installationToken', b'DM_SMASH_OUTPUT_HEIGHT']
        with z.open(binary) as f:
            tail = b''
            while markers and (chunk := f.read(1024*1024)):
                block = tail + chunk
                markers = [m for m in markers if m not in block]
                tail = block[-80:]
        if markers:
            raise ValueError('Missing activation, pad or resolution markers')
    print('IPA markers and existing Thai RomFS identity verified')

if __name__ == '__main__':
    {'install':install,'verify':verify}[sys.argv[1]](pathlib.Path(sys.argv[2]))
