"""Check installed features and compare the previous encrypted IPA without extracting it."""
import io
import json
import os
from pathlib import Path
import plistlib
import sys
from zipfile import ZipFile
from prepare import BUDGET, GAME, HEIGHTS, OUTPUT, defaults

HERE = Path(__file__).resolve().parent


def verify(z):
    ref, = [n for n in z.namelist() if n.endswith(".app/romfs.id")]
    base = ref[:-len("romfs.id")]
    plist = plistlib.loads(z.read(base + "Info.plist"))
    if not all(plist.get(k) is True for k in ("UIFileSharingEnabled", "LSSupportsOpeningDocumentsInPlace")):
        raise ValueError("Files sharing unavailable")
    need = [b"SR4Activation", GAME.encode(), b"installationToken", b"activationCode",
            b"dragon-ball-activation.fcprakit02443.workers.dev", b"NXButtonFiles", b"custom_buttons",
            b"layout.json", b"nxPlaceControls", OUTPUT.encode(), BUDGET.encode()]
    with z.open(base + plist["CFBundleExecutable"]) as src:
        tail = b""
        while need and (chunk := src.read(1024 * 1024)):
            block = tail + chunk
            need = [k for k in need if k not in block]
            tail = block[-128:]
    if need:
        raise ValueError(f"Missing IPA markers {need}")
    menu = json.loads(z.read(base + "dm/launcher.json"))
    cap, budget = defaults()
    for key, value, options in [(OUTPUT, cap, HEIGHTS), (BUDGET, budget, {"32", "0"}), ("DM_FPS", "0", {"0", "30", "60"})]:
        row, = [r for r in menu["settings"] if r["env"] == key]
        if row["default"] != value or set(dict(row["options"])) != options:
            raise ValueError("Invalid launcher choice " + key)
    env = base + "dm/env.txt"
    if env in z.namelist() and any(line.strip().partition("=")[0] in {BUDGET, OUTPUT, "DM_FPS"}
                                   for line in z.read(env).decode().splitlines()):
        raise ValueError("App environment locks player choices")
    print("V3 activation, Files controls, resolution, FPS and memory checks passed. Minimum iOS", plist.get("MinimumOSVersion"))
    return z.read(ref).decode()


def compare(previous, current):
    from tools.build_private_game_ipa import load_aes_zip
    import romfs_image
    with load_aes_zip().AESZipFile(previous) as archive:
        archive.setpassword(os.environ["ZIP_PASSWORD"].encode())
        old, = archive.infolist()
        if old.filename != "SaintsRowIV.ipa" or old.file_size > 512 * 1024**2:
            raise ValueError("Unexpected V2 file")
        with ZipFile(io.BytesIO(archive.read(old))) as z:
            ref, = [n for n in z.namelist() if n.endswith(".app/romfs.id")]
            old_id = z.read(ref).decode()
            if romfs_image.parse_identity(old_id).get("title") != "01008D100D43E000":
                raise ValueError("Wrong V2 title")
            return romfs_image.same_identity(old_id, current)


if __name__ == "__main__":
    tmp = Path(os.environ["RUNNER_TEMP"])
    sys.path.insert(0, str(HERE.parents[2]))
    sys.path.insert(0, str(Path.cwd() / "dm/tools"))
    with ZipFile(tmp / "SaintsRowIV.ipa") as z:
        current = verify(z)
    try:
        compatible = "MATCH" if compare(tmp / "sr4-old/SaintsRowIV-IPA.zip", current) else "DIFFERENT"
    except Exception as exc:
        compatible = "UNKNOWN (" + type(exc).__name__ + ")"
    print("V2 RomFS comparison:", compatible)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
        print("V2 RomFS comparison —", compatible, file=report)
