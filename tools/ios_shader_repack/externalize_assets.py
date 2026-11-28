"""Create a signing-only IPA and export its exact game and shader data."""
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import zipfile

source = Path(sys.argv[1])
destination = source.parent
data = destination / "game-data"
with zipfile.ZipFile(source) as original:
    entries = original.infolist()
    names = [entry.filename for entry in entries]
    roots = [name.removesuffix("Info.plist") for name in names
             if re.fullmatch(r"Payload/[^/]+[.]app/Info[.]plist", name)]
    if len(roots) != 1 or len(set(names)) != len(names):
        raise SystemExit("Expected a single app with unique archive entries")
    root = roots[0]
    romfs = root + "romfs.img"
    shaders = [name for name in names if re.fullmatch(
        re.escape(root) + r"msl/(?:p[0-9]+/)?b-[a-zA-Z0-9_]+[.]img", name)]
    if romfs not in names or not shaders:
        raise SystemExit("Expected bundled RomFS and shader images")
    output = destination / "DemonSlayer2-Slim.ipa"
    with zipfile.ZipFile(output, "x") as slim:
        for entry in entries:
            name = entry.filename
            relative = name[len(root):] if name.startswith(root) else ""
            if name == romfs or relative.startswith("msl/"):
                if not entry.is_dir():
                    parts = PurePosixPath(relative).parts
                    if ".." in parts or relative.startswith("/") or "\\" in relative:
                        raise SystemExit("Unsafe asset path")
                    target = data.joinpath(*parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with original.open(entry) as incoming, target.open("xb") as outgoing:
                        shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
                continue
            with original.open(entry) as incoming, slim.open(entry, "w", force_zip64=entry.file_size >= 2**31) as outgoing:
                shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
        slim.writestr(root + "ExternalShaders", "1\n")
with zipfile.ZipFile(output) as check:
    if bad := check.testzip():
        raise SystemExit(f"Invalid IPA member: {bad}")
print(f"Signing IPA: {output.stat().st_size:,} bytes", flush=True)
