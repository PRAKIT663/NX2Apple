"""Report counts only. Never publish extracted files, shader binaries or raw logs."""
from collections import Counter
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path.cwd() / "dm/tools"))
from romfs import Image

work = Path(os.environ["RUNNER_TEMP"]) / "sr4-work"
for image in sorted((work / "extract").glob("*/RomFS.img")):
    fs = Image(image)
    counts = Counter()
    for i in range(fs.count):
        if not fs.entry(i)[4]:
            continue
        ext = Path(fs.name(i).decode(errors="replace")).suffix.lower()
        counts[ext if re.fullmatch(r"\.[a-z0-9_]{1,20}", ext) else "other"] += 1
    print("RomFS extension counts:", counts.most_common(20))
for table in (work / "profile").glob("*/*.tsv"):
    if table.name in ("game.tsv", "shader_map.tsv", "shader_versions.tsv"):
        with table.open("rb") as f:
            print(table.name, sum(1 for row in f if row.strip() and not row.startswith(b"#")), "rows")
