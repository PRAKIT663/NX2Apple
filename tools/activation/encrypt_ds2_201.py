"""Only expose AES-256 encrypted private build artifacts."""
import os
from pathlib import Path
import sys

import pyzipper


def archive(target, items, password):
    with pyzipper.AESZipFile(target, "x", compression=pyzipper.ZIP_STORED,
                            encryption=pyzipper.WZ_AES, allowZip64=True) as out:
        out.setpassword(password)
        out.setencryption(pyzipper.WZ_AES, nbits=256)
        for path, name in items:
            if path.is_symlink() or not path.is_file():
                raise ValueError("Unexpected artifact path")
            out.write(path, name)
    with pyzipper.AESZipFile(target) as result:
        result.setpassword(password)
        entries = result.infolist()
        if len(entries) != len(items) or any(
                not e.flag_bits & 1 or e.wz_aes_strength != 3 for e in entries):
            raise ValueError("Artifact is not fully AES-256 encrypted")
        for member in entries:
            with result.open(member) as stream:
                while stream.read(8 << 20):
                    pass


def main():
    root = Path(sys.argv[1]).resolve()
    raw = os.environ.pop("ARTIFACT_PASSWORD", "")
    if len(raw) < 16 or not raw.strip():
        raise SystemExit("Missing strong artifact password")
    password = raw.encode("utf-8")
    out = root / "ds2-encrypted"
    out.mkdir()
    if os.environ.get("PACK_OK") == "true":
        slim = root / "DemonSlayer2-Slim.ipa"
        game = root / "game-data"
        files = sorted(game.rglob("*"))
        if any(p.is_symlink() for p in files):
            raise ValueError("Unexpected symlink in game data")
        parts = [(p, p.relative_to(game).as_posix()) for p in files if p.is_file()]
        if not parts or not slim.is_file():
            raise ValueError("Missing matching IPA or game data")
        # The original bundled IPA is redundant once separation succeeded.
        (root / "NxNative.ipa").unlink(missing_ok=True)
        archive(out / "DS2-v201-IPA.zip", [(slim, slim.name)], password)
        archive(out / "DS2-v201-Game-Data.zip", parts, password)
    log = root / "ds2-build.log"
    if log.is_file():
        archive(out / "DS2-v201-build-log.zip", [(log, log.name)], password)
    print("Private artifacts encrypted and read back.")


if __name__ == "__main__":
    main()
