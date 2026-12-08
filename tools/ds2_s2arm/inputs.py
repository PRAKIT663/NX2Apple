"""Stage private game packages from the shared outer ZIP for S2Arm import."""
import os
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from tools.build_private_game_ipa import download
from tools.naruto_s2arm.inputs import fetch, prepare
from tools.ds2_s2arm.check_inputs import SOURCES


def stage_bundle(root, url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (parts.scheme != "https" or not (host == "gofile.io" or host.endswith(".gofile.io"))
            or not parts.path.startswith("/download/") or not parts.path.lower().endswith(".zip")):
        raise SystemExit("This build expects the direct Gofile ZIP configured for Demon Slayer 2")
    bundle = root / "sources.zip"
    download("Demon Slayer source ZIP", url, bundle)
    # Only the runner's temporary download is shortened. ZipFile keeps the
    # validated directory in memory while we consume entries from the end.
    with bundle.open("r+b") as backing, zipfile.ZipFile(backing) as archive:
        selected = []
        for role, name in SOURCES.items():
            hits = [entry for entry in archive.infolist() if not entry.is_dir()
                    and "__MACOSX" not in PurePosixPath(entry.filename).parts
                    and PurePosixPath(entry.filename).name.casefold() == name.casefold()]
            if len(hits) != 1 or not hits[0].file_size:
                raise SystemExit(f"{role}: missing, duplicate, or empty source")
            selected.append((hits[0].header_offset, role, hits[0]))
        for offset, role, entry in sorted(selected, reverse=True):
            if entry.file_size > shutil.disk_usage(root).free:
                raise SystemExit(f"{role}: insufficient free disk to extract source")
            target = root / (role + ".download")
            with archive.open(entry) as reader, target.open("xb") as output:
                shutil.copyfileobj(reader, output, 4 << 20)
            if target.stat().st_size != entry.file_size:
                raise SystemExit(f"{role}: incomplete source file")
            # archive.open has consumed and CRC-checked the entire member.
            backing.truncate(offset)
            prepare(root, role, local_source=target)
            print(f"{role}: verified ZIP member and staged packages", flush=True)
    bundle.unlink()


if __name__ == "__main__":
    root = Path(sys.argv[1])
    (root / "packages").mkdir()
    fetch("KEYS_URL", root / "prod.keys")
    stage_bundle(root, os.environ["DS2_SOURCE_FOLDER_URL"].strip())
