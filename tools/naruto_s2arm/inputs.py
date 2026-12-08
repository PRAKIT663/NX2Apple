"""Prepare the private packages without copying archive pathnames into the workspace."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit
import libarchive
import rarfile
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


def package_suffix(filename):
    path = Path(filename)
    suffix = path.suffix.lower()
    return suffix if suffix in FORMATS and not path.name.startswith("._") else None


def output_path(root, label, count, suffix, size):
    if not size or size < 0 or size > shutil.disk_usage(root).free:
        raise SystemExit(f"{label}: insufficient space or invalid package size")
    return root / "packages" / f"{label}-{count}{suffix}"


def prepare(root, label, local_source=None):
    source = local_source or root / (label + ".download")
    if local_source is None:
        fetch(label.upper() + "_URL", source)
    with source.open("rb") as stream:
        suffix = header_type(stream.read(512))
    if suffix:
        source.rename(root / "packages" / (label + suffix))
        return
    if rarfile.is_rarfile(source):
        print(f"{label}: extracting RAR package members", flush=True)
        rar_path = source.with_suffix(".rar")
        source.rename(rar_path)
        source = rar_path
        # Use the original solid stream, including its preceding dictionary blocks.
        rarfile.USE_EXTRACT_HACK = False
        rarfile.tool_setup(unar=False, sevenzip=False, sevenzip2=False, bsdtar=False)
        result = subprocess.run(["unrar", "t", "-idq", "-p-", str(source)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        if result.returncode:
            raise SystemExit(f"{label}: UnRAR integrity check failed (exit {result.returncode})")
        with rarfile.RarFile(source, errors="strict") as archive:
            members = ((info.filename, info.file_size, info) for info in archive.infolist()
                       if info.is_file() and not info.file_redir)
            count = 0
            for filename, size, info in members:
                suffix = package_suffix(filename)
                if not suffix:
                    continue
                target = output_path(root, label, count, suffix, size)
                with archive.open(info) as reader, target.open("xb") as out:
                    shutil.copyfileobj(reader, out, length=1 << 20)
                if target.stat().st_size != size:
                    raise SystemExit(f"{label}: incomplete RAR member")
                count += 1
    else:
        count = 0
        with libarchive.file_reader(str(source)) as archive:
            for entry in archive:
                suffix = package_suffix(os.fsdecode(entry.pathname))
                if not suffix or not entry.isfile or entry.islnk:
                    continue
                target = output_path(root, label, count, suffix, entry.size)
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
