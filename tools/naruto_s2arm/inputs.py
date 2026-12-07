"""Prepare the private packages without copying archive pathnames into the workspace."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit
import libarchive
from tools.build_private_game_ipa import download

FORMATS = {".nsp", ".nsz", ".xci", ".xcz"}


def fetch(name, target):
    url = os.environ[name].strip()
    if not url:
        raise SystemExit(f"Missing {name}")
    if re.fullmatch(r"[A-Za-z0-9_-]{20,}", url) or urlsplit(url).hostname in {"drive.google.com", "www.drive.google.com"}:
        cmd = ["gdown", "--quiet", "-O", str(target), url]
        if subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            raise SystemExit(f"{name}: Google Drive download failed")
    else:
        download(name, url, target)


def header_type(header):
    if header[:4] == b"PFS0":
        return ".nsp"
    if header[256:260] == b"HEAD":
        return ".xci"
    return None


def prepare(root, label):
    source = root / (label + ".download")
    fetch(label.upper() + "_URL", source)
    with source.open("rb") as stream:
        suffix = header_type(stream.read(512))
    if suffix:
        source.rename(root / "packages" / (label + suffix))
        return
    count = 0
    with libarchive.file_reader(str(source)) as archive:
        for entry in archive:
            member = Path(os.fsdecode(entry.pathname))
            if not entry.isfile or entry.islnk or member.name.startswith("._") or member.suffix.lower() not in FORMATS:
                continue
            if not entry.size or entry.size > shutil.disk_usage(root).free:
                raise SystemExit(f"{label}: insufficient space or invalid package size")
            target = root / "packages" / f"{label}-{count}{member.suffix.lower()}"
            with target.open("xb") as out:
                for block in entry.get_blocks():
                    out.write(block)
            if target.stat().st_size != entry.size:
                raise SystemExit(f"{label}: incomplete package")
            count += 1
    if not count:
        raise SystemExit(f"{label}: no game packages")
    source.unlink()


if __name__ == "__main__":
    root = Path(sys.argv[1])
    (root / "packages").mkdir()
    fetch("KEYS_URL", root / "prod.keys")
    for label in ("game", "update", "dlc"):
        prepare(root, label)
