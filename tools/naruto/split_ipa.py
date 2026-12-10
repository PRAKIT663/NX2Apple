"""Split the verified Naruto #102 download without changing the game executable."""
import copy
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import tempfile
import zipfile

from tools.build_private_game_ipa import load_aes_zip, read_artifact_password, write_encrypted_zip


def split(source, signing, data, *, external_image=None, expected_dlc=2):
    output = signing / "Naruto-Storm-4-Slim.ipa"
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(output, "x") as slim:
        names = original.namelist()
        roots = [n.removesuffix("Info.plist") for n in names
                 if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
        if len(roots) != 1 or len(names) != len(set(names)):
            raise ValueError("Expected one game app with unique ZIP entries")
        root = roots[0]
        for entry in original.infolist():
            rel = entry.filename.removeprefix(root)
            if entry.filename.startswith(root) and (rel == "romfs.img" or rel.startswith(("romfs/", "aoc/"))):
                if entry.is_dir():
                    continue
                parts = PurePosixPath(rel).parts
                if ".." in parts or "\\" in rel:
                    raise ValueError("Invalid game data path")
                dest = data.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                writer = dest.open("xb")
            else:
                writer = slim.open(copy.copy(entry), "w", force_zip64=entry.file_size >= 2**31)
            with writer, original.open(entry) as reader:
                shutil.copyfileobj(reader, writer, 1024 * 1024)
    if external_image is not None:
        os.link(external_image, data / "romfs.img")
    if not ((data / "romfs.img").is_file() or (data / "romfs").is_dir()):
        raise ValueError("Missing RomFS")
    dlc = [p for p in (data / "aoc").rglob("*") if p.is_file() and p.stat().st_size]
    if len(dlc) != expected_dlc:
        raise ValueError(f"Expected {expected_dlc} DLC files, found {len(dlc)}")
    with zipfile.ZipFile(output) as slim:
        if slim.testzip() is not None or not any(n.startswith(root + "msl/") for n in slim.namelist()):
            raise ValueError("Slim IPA or bundled shader verification failed")
    print(f"Slim IPA: {output.stat().st_size} bytes. Verified {len(dlc)} DLC files.")


def main():
    encrypted, output = map(Path, sys.argv[1:])
    password = read_artifact_password()
    aes = load_aes_zip()
    output.mkdir()
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        signing, data = work / "signing", work / "data"
        signing.mkdir()
        data.mkdir()
        source = work / "original.ipa"
        with aes.AESZipFile(encrypted) as archive:
            if archive.namelist() != ["Naruto-Storm-4.ipa"]:
                raise ValueError("Unexpected source archive")
            with archive.open("Naruto-Storm-4.ipa", pwd=password) as reader, source.open("xb") as dest:
                shutil.copyfileobj(reader, dest, 1024 * 1024)
        encrypted.unlink()
        split(source, signing, data)
        source.unlink()
        for folder, label in [(signing, "Slim-IPA"), (data, "Game-Data")]:
            path = output / f"Naruto-{label}.zip"
            write_encrypted_zip(folder, path, password)
            with aes.AESZipFile(path) as archive:
                archive.setpassword(password)
                expected = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
                if set(archive.namelist()) != expected or archive.testzip() is not None:
                    raise ValueError(f"{label} encrypted ZIP verification failed")


if __name__ == "__main__":
    main()
