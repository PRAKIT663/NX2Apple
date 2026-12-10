"""Check the game's external RomFS against the identity embedded by NxNative."""
from pathlib import Path
import re
import sys
import zipfile


def check_pair(ipa, image, romfs):
    with zipfile.ZipFile(ipa) as app:
        entries = app.namelist()
        roots = [n.removesuffix("Info.plist") for n in entries
                 if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
        if len(roots) != 1:
            raise ValueError("Expected one app in the IPA")
        root = roots[0]
        if root + "romfs.img" in entries or any(n.startswith(root + "romfs/") for n in entries):
            raise ValueError("The IPA contains bundled game data")
        required = app.read(root + "romfs.id").decode("ascii")
    if not romfs.same_identity(required, romfs.identity(image)):
        raise ValueError("External RomFS differs from the identity in the IPA")


if __name__ == "__main__":
    ipa, manifest, engine_tools = map(Path, sys.argv[1:])
    sys.path.insert(0, str(engine_tools.resolve()))
    import romfs_image
    check_pair(ipa, Path(manifest.read_text(encoding="utf-8")), romfs_image)
