"""Apply the Naruto touch layout and A16 display policy to the BC fallback engine."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

here = Path(__file__).resolve().parent
engine = Path(sys.argv[1]).resolve()
source = engine / "dm/ios/Sources"
profile = json.loads((here / "Naruto-Arena.json").read_text())
groups = profile["groups"]
allowed = {"A", "B", "X", "Y", "stick", "dpad", "zl", "zr", "minus", "plus", "l3", "r3"}
if profile["format"] != "naruto-pad-v1" or not set(groups) <= allowed:
    raise ValueError("Invalid bundled layout")
items = []
for name, position in groups.items():
    x, y, scale = map(float, position.split(","))
    if not (0 <= x <= 1 and 0 <= y <= 1 and .5 <= scale <= 2):
        raise ValueError(f"Invalid button geometry for {name}")
    items.append("@" + json.dumps(name) + ": @" + json.dumps(position))
subprocess.run(["git", "apply", "--check", here / "ios.patch"], cwd=engine, check=True)
subprocess.run(["git", "apply", here / "ios.patch"], cwd=engine, check=True)
subprocess.run(["git", "apply", here / "thai-menu.patch"], cwd=engine, check=True)
subprocess.run(["git", "apply", here / "re4-a16.patch"], cwd=engine, check=True)
subprocess.run(["git", "apply", here / "render-fps.patch"], cwd=engine, check=True)
shutil.copyfile(here / "NarutoPadFiles.inc", source / "NarutoPadFiles.inc")
(source / "NarutoArena.h").write_text("#define NR_ARENA_GROUPS @{" + ", ".join(items) + "}\n")

# Compile the gate into the Naruto game controller before starting the launcher.
front = source / "front_ios.m"
text = front.read_text()
start = '    self.launched = YES; g_root = self;'
end = '    front_ios_notify_ask();'
if text.count(start) != 1 or text.count(end) != 1:
    raise ValueError("Unexpected iOS startup path")
text = text.replace(start, start + '\n    NRActivate(self, ^{').replace(end, end + '\n    });')
front.write_text(text.replace('#import <UIKit/UIKit.h>', '#import <UIKit/UIKit.h>\n#import "NarutoActivation.h"', 1))
shutil.copyfile(here / "NarutoActivation.h", source / "NarutoActivation.h")

