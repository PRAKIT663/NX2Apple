"""Validate a standalone Saints Row IV build against the exact data image it requests."""
import os
from pathlib import Path, PurePosixPath
import plistlib
import sys
import zipfile

TITLE = "01008D100D43E000"


def check_ipa(ipa, work, romfs):
    with zipfile.ZipFile(ipa) as z:
        refs = [n for n in z.namelist() if n.startswith("Payload/") and n.endswith(".app/romfs.id")]
        if len(refs) != 1 or len(PurePosixPath(refs[0]).parts) != 3:
            raise ValueError("Expected one external RomFS reference in the IPA")
        for name in z.namelist():
            p = PurePosixPath(name.lower())
            if p.name in {"romfs.img", "prod.keys", "title.keys"} or p.suffix in {".nsp", ".nsz", ".xci", ".xcz"}:
                raise ValueError("Unexpected input embedded in the IPA")
        prefix = refs[0].rsplit("/", 1)[0] + "/"
        info = plistlib.loads(z.read(prefix + "Info.plist"))
        if info["CFBundleIdentifier"] != "org.nxnative." + TITLE.lower():
            raise ValueError("Unexpected application identifier")
        with z.open(prefix + info["CFBundleExecutable"]) as f:
            if f.read(8) != bytes.fromhex("cffaedfe0c000001"):
                raise ValueError("Expected an arm64 Mach-O executable")
        line = z.read(refs[0]).decode()
        identity = romfs.parse_identity(line)
        if identity.get("title") != TITLE or z.testzip() is not None:
            raise ValueError("Wrong title or damaged IPA")
    for image in sorted((work / "extract").glob("*/RomFS*.img")):
        if image.is_file() and not image.is_symlink() and romfs.same_identity(romfs.identity(image), line):
            print(f"Verified ARM64 IPA and matching RomFS for {TITLE}, version {identity.get('version')}, {identity['size']} bytes")
            return image
    raise ValueError("RomFS size or index did not match the IPA")


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.build_private_game_ipa import write_encrypted_zip, load_aes_zip
    sys.path.insert(0, str(Path.cwd() / "dm/tools"))
    import romfs_image
    password = os.environ.pop("ZIP_PASSWORD").encode()
    tmp = Path(os.environ["RUNNER_TEMP"])
    ipa = tmp / "SaintsRowIV.ipa"
    image = check_ipa(ipa, tmp / "sr4-work", romfs_image)
    for part, source, name in (("IPA", ipa, ipa.name), ("RomFS", image, "romfs.img")):
        folder = tmp / ("sr4-" + part)
        folder.mkdir()
        os.link(source, folder / name)
        target = tmp / f"SaintsRowIV-{part}.zip"
        write_encrypted_zip(folder, target, password)
        with load_aes_zip().AESZipFile(target) as z:
            z.setpassword(password)
            if z.namelist() != [name] or z.getinfo(name).file_size != source.stat().st_size or z.testzip() is not None:
                raise ValueError("Encrypted output failed verification")
        print(f"Verified {part} AES-256 ZIP, {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
