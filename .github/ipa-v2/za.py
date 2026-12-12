"""Gate the existing Z-A launcher at startup and check the finished IPA."""
import pathlib
import plistlib
import shutil
import sys
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
GAME = "pokemon-legends-za"
EXPECTED = dict(title="0100F43008C44000", version="2.0.2", build="v393216")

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
    guard = '''    ZAActivation *activation = [ZAActivation new];
    __weak SceneDelegate *owner = self;
    activation.onAllowed = ^{
        SceneDelegate *delegate = owner;
        if (!delegate || ![delegate.window.rootViewController isKindOfClass:ZAActivation.class]) return;
        delegate.window.rootViewController = front_ios_root();
        front_ios_focus_event(UIApplication.sharedApplication.applicationState == UIApplicationStateActive ? 3 : 0);
    };
    self.window.rootViewController = activation;'''
    marker = '@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>'
    edit(src / "main.m", [(marker, '#import "ZAActivation.h"\n'+marker), (entry, guard)])
    shutil.copyfile(HERE / "ZAActivation.h", src / "ZAActivation.h")
    edit(ios / "project.yml", [('      - sdk: Photos.framework','      - sdk: Photos.framework\n      - sdk: Security.framework')])

def inspect_ipa(ipa, check_activation=True):
    with zipfile.ZipFile(ipa) as z:
        names = [n for n in z.namelist() if n.endswith(".app/romfs.id")]
        if len(names) != 1 or any(n.lower().endswith("/romfs.img") for n in z.namelist()):
            raise ValueError("Expected exactly one external RomFS reference")
        base = names[0].rsplit("/", 1)[0] + "/"
        info = plistlib.loads(z.read(base + "Info.plist"))
        if info["CFBundleIdentifier"] != "org.nxnative.0100f43008c44000":
            raise ValueError("Unexpected bundle ID")
        parts = z.read(names[0]).decode().split()
        if not parts or parts[0] != "DMROMFSID1":
            raise ValueError("Missing RomFS identity")
        fields = dict(p.split("=", 1) for p in parts[1:])
        if not EXPECTED.items() <= fields.items() or int(fields["size"]) <= 0 or len(fields["index"]) != 16:
            raise ValueError("Expected Z-A 2.0.2, v393216")
        if check_activation:
            binary = base + info["CFBundleExecutable"]
            markers = [b"ZAActivation", GAME.encode(), b"Pokemon-Legends-ZA/redeemed/v1",
                       b"dragon-ball-activation.fcprakit02443.workers.dev", b"installationToken"]
            with z.open(binary) as f:
                tail = b""
                while markers and (chunk := f.read(1024*1024)):
                    block = tail + chunk
                    markers = [m for m in markers if m not in block]
                    tail = block[-128:]
            if markers:
                raise ValueError("Missing activation markers")
        return fields["size"], fields["index"]


def verify(ipa, previous):
    current = inspect_ipa(ipa)
    print("Verified Z-A 2.0.2, bundle ID, activation markers and external RomFS reference")
    if previous.is_file():
        if inspect_ipa(previous, False) != current:
            raise ValueError("External RomFS identity changed from the original Z-A build")
        print("Matched original Z-A build 3 RomFS size and index")
    else:
        print("::warning::Old IPA unavailable, previous RomFS comparison skipped")


if __name__ == "__main__":
    {"install": install, "verify": verify}[sys.argv[1]](*map(pathlib.Path, sys.argv[2:]))
