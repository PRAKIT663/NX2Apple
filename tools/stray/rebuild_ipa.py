"""Rebuild only the Stray iOS shell around the verified A16 game framework."""
from pathlib import Path, PurePosixPath
import os
import shutil
import stat
import tempfile
import zipfile

from tools import build_ios_ipa as ipa
from tools import build_private_game_ipa as private

PROFILE = "A16_Optimized"
TITLE = "010075101EF84000"
STEM = f"NX2Apple-{PROFILE}-standalone-slim-unsigned"


def extract_framework(source, directory):
    with zipfile.ZipFile(source) as archive:
        manifests = [PurePosixPath(n) for n in archive.namelist()
                     if PurePosixPath(n).match("Payload/*.app/Frameworks/*.framework/game.manifest.json")]
        if len(manifests) != 1:
            raise ValueError("Expected one game framework in the source IPA.")
        prefix = manifests[0].parent
        if len(prefix.parts) != 4 or prefix.parts[0] != "Payload":
            raise ValueError("Unexpected framework location.")
        framework = directory / prefix.name
        for member in archive.infolist():
            path = PurePosixPath(member.filename)
            if member.is_dir() or not path.is_relative_to(prefix):
                continue
            rel = path.relative_to(prefix)
            mode = member.external_attr >> 16
            if ".." in rel.parts or stat.S_ISLNK(mode):
                raise ValueError("Unexpected framework member.")
            target = framework / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
            target.chmod(0o755 if mode & 0o111 else 0o644)
    metadata = ipa.manifest_for(framework)
    if metadata["title_id"].upper() != TITLE or not metadata.get("romfs_identity"):
        raise ValueError("Expected the previously verified Stray framework and RomFS identity.")
    return framework


def main():
    private.require_dispatch()
    password = private.read_artifact_password()
    base = Path(os.environ["RUNNER_TEMP"])
    source = base / "stray-source" / (STEM + "-encrypted.zip")
    aes = private.load_aes_zip()
    ipa.require_tools()
    with tempfile.TemporaryDirectory(dir=base) as work:
        root = Path(work)
        original = root / "source.ipa"
        with aes.AESZipFile(source) as archive:
            member = archive.getinfo(STEM + ".ipa")
            if getattr(member, "wz_aes_strength", None) != 3:
                raise ValueError("The source IPA must be AES-256 protected.")
            with archive.open(member, pwd=password) as src, original.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
        framework = extract_framework(original, root)
        built = ipa.archive_shell(PROFILE, root, framework, standalone=True, reuse_framework=True)
        private.check_slim_ipa(built, framework)
        with zipfile.ZipFile(built) as archive:
            binary = archive.read("Payload/DmShell.app/DmShell")
            if b"StrayActivationController" in binary:
                raise ValueError("The Stray activation controller was linked into the rebuilt shell.")
        private.write_encrypted_zip(built.parent, base / "Stray-A16-Slim-IPA.zip", password)


if __name__ == "__main__":
    main()
