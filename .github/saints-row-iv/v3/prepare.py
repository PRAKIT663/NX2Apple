"""Apply V3 to the disposable engine tree before any game data is downloaded."""
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
GAME = "saints-row-iv"
OUTPUT = "DM_SR4_OUTPUT"
BUDGET = "DM_NVN_UPLOAD_SRC_MB"
HEIGHTS = {"0", "480", "540", "720", "1080", "-1"}


def defaults():
    cap = os.environ.get("SR4_HEIGHT", "0")
    low = os.environ.get("SR4_LOW", "true")
    if cap not in HEIGHTS or low not in ("true", "false"):
        raise ValueError("Invalid display defaults")
    return cap, "32" if low == "true" else "0"


def edit(path, edits):
    text = path.read_text()
    for before, after in edits:
        if text.count(before) != 1:
            raise ValueError(f"Unexpected {path.name} contract for {before[:48]}")
        text = text.replace(before, after)
    path.write_text(text)


def settings(dm):
    cap, budget = defaults()
    table = dm / "games/settings.tsv"
    rows = table.read_text().splitlines()
    result = []
    for row in rows:
        fields = row.split("\t")
        if fields[0] == "DM_FPS":
            continue
        if fields[0] == "DM_OPMODE":
            fields[3] = "0"
        if fields[0] == "DM_SHOW_FPS":
            result.extend([
                [OUTPUT, "choice", "0=อัตโนมัติ,480=480p,540=540p,720=720p,1080=1080p,-1=ตามหน้าจอ",
                 cap, "platform:ios", "Game", "ความละเอียดภาพออก",
                 "อัตโนมัติใช้ 540p และลดเหลือ 480p เมื่อเครื่องร้อนหรือเปิดโหมดประหยัดพลังงาน", "level=basic"],
                [BUDGET, "choice", "32=เปิด,0=ปิด", budget, "platform:ios", "Game",
                 "Low Memory", "จำกัดข้อมูลต้นทางสำหรับอัปโหลด NVN ที่ 32 MiB ต่อชุด มีผลเมื่อเริ่มเกมใหม่", "level=basic"],
                ["DM_FPS", "choice", "0=อัตโนมัติ,30=30 FPS,60=60 FPS", "0", "platform:ios", "Game",
                 "จำกัดเฟรมเรต", "ความลื่นขึ้นอยู่กับเกมและอุปกรณ์ มีผลเมื่อเริ่มเกมใหม่", "level=basic"]
            ])
            fields[3], fields[6] = "1", "แสดงอัตราเฟรม"
        result.append(fields)
    for key in (OUTPUT, BUDGET, "DM_FPS", "DM_SHOW_FPS"):
        if sum(r[0] == key for r in result) != 1:
            raise ValueError("Invalid settings table")
    metal = (dm / "gfx/nvn/nvn_mtl.m").read_text()
    for key in (BUDGET, "DM_FPS"):
        if f'getenv("{key}")' not in metal:
            raise ValueError("Missing NVN runtime setting " + key)
    table.write_text("".join("\t".join(r) + "\n" for r in result))


def install(root, overlay):
    defaults()
    sys.path.insert(0, str(overlay.resolve()))
    from install import install as overlay_install
    overlay_install(root, False)
    dm = root / "dm"
    src = dm / "ios/Sources"
    settings(dm)
    entry = '    self.window.rootViewController = front_ios_root();'
    guard = '''    SR4Activation *gate = [SR4Activation new];
    __weak SceneDelegate *owner = self;
    gate.onAllowed = ^{
        SceneDelegate *delegate = owner;
        if (!delegate || ![delegate.window.rootViewController isKindOfClass:SR4Activation.class]) return;
        delegate.window.rootViewController = front_ios_root();
        front_ios_focus_event(UIApplication.sharedApplication.applicationState == UIApplicationStateActive ? 3 : 0);
    };
    self.window.rootViewController = gate;'''
    marker = '@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>'
    edit(src / "main.m", [(marker, '#import "SR4Activation.h"\n' + marker), (entry, guard)])
    shutil.copyfile(HERE / "SR4Activation.h", src / "SR4Activation.h")
    edit(src.parent / "project.yml", [('      - sdk: Photos.framework',
         '      - sdk: Photos.framework\n      - sdk: Security.framework')])
    # Use the display's short edge and preserve the existing TV width cap.
    background = '        self.backgroundColor = UIColor.blackColor;\n    }\n    return self;\n}'
    scale = '    l.contentsScale = scale;'
    live = '    if (!strcmp(env, "DM_SHOW_FPS"))'
    edit(src / "front_ios.m", [
        (background, '''        self.backgroundColor = UIColor.blackColor;
        NSNotificationCenter *power = NSNotificationCenter.defaultCenter;
        [power addObserver:self selector:@selector(srDisplayChanged:) name:NSProcessInfoThermalStateDidChangeNotification object:nil];
        [power addObserver:self selector:@selector(srDisplayChanged:) name:NSProcessInfoPowerStateDidChangeNotification object:nil];
    }
    return self;
}
- (void)srDisplayChanged:(NSNotification *)note {
    dispatch_async(dispatch_get_main_queue(), ^{ [self setNeedsLayout]; });
}'''),
        (scale, '''    const char *option = getenv("DM_SR4_OUTPUT");
    int cap = option ? atoi(option) : 0;
    if (!cap) {
        NSProcessInfo *device = NSProcessInfo.processInfo;
        cap = device.lowPowerModeEnabled || device.thermalState >= NSProcessInfoThermalStateSerious ? 480 : 540;
    }
    CGFloat edge = MIN(self.bounds.size.width, self.bounds.size.height);
    if (edge <= 0) return;
    if (cap > 0) scale = MIN(scale, cap / edge);
''' + scale),
        ('CGSizeMake(self.bounds.size.width * l.contentsScale, self.bounds.size.height * l.contentsScale)',
         'CGSizeMake(round(self.bounds.size.width * scale), round(self.bounds.size.height * scale))'),
        (live, '''    if (!strcmp(env, "DM_SR4_OUTPUT")) {
        if (value) [g_root.game setNeedsLayout];
        return true;
    }
''' + live)])
    # Keep the native silhouettes, pad opacity and controller visibility rules.
    pad = src / "DmGamepad.m"
    colors = {"Idle":".24 green:.055 blue:.40 alpha:.66", "On":".63 green:.23 blue:.89 alpha:.96",
              "Line":"1 green:.76 blue:.34 alpha:.96", "RingFill":".13 green:.025 blue:.23 alpha:.45",
              "Text":"1 green:.88 blue:.58 alpha:1", "TextOn":"1 green:1 blue:1 alpha:1"}
    changes = []
    for name, rgb in colors.items():
        old, = [line for line in pad.read_text().splitlines() if line.startswith(f"    _c{name} = [UIColor ")]
        changes.append((old, f"    _c{name} = [UIColor colorWithRed:{rgb} * op];"))
    edit(pad, changes)
    edit(src / "NXGamepad.inc", [('(_stick[i] ? k_on : k_idle)', '(_stick[i] ? _cOn : _cIdle)')])
    print("Installed Saints Row IV activation, Files controls, display and NVN budget", defaults())


if __name__ == "__main__":
    install(Path(sys.argv[1]), Path(sys.argv[2]))
