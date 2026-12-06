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
shutil.copyfile(here / "NarutoPadFiles.inc", source / "NarutoPadFiles.inc")
(source / "NarutoArena.h").write_text("#define NR_ARENA_GROUPS @{" + ", ".join(items) + "}\n")
