"""Stage the MK11 IPA and matching external assets, then encrypt each artifact."""
import copy
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
import zipfile

from tools import build_private_game_ipa as private


def split(source, image, romfs, chain, slim, data):
    with zipfile.ZipFile(source) as original:
        names = original.namelist()
        roots = [n.removesuffix("Info.plist") for n in names
                 if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", n)]
        if len(roots) != 1 or len(set(names)) != len(names):
            raise ValueError("Expected one app with unique ZIP paths")
        root = roots[0]
        if root + "romfs.img" in names or root + "romfs/" in names:
            raise ValueError("Build with --romfs separate")
        stamp = original.read(root + "romfs.id").decode()
        if not romfs.same_identity(stamp, romfs.identity(image)):
            raise ValueError("RomFS does not match the IPA identity")
        shader = f"msl/b-{chain}.img"
        if root + shader not in names:
            raise ValueError("Missing the shader library for this engine revision")

        with zipfile.ZipFile(slim, "x") as out:
            for entry in original.infolist():
                name = entry.filename
                if name.startswith(root + "romfs/"):
                    raise ValueError("Unexpected bundled RomFS files")
                if name.startswith(root + "msl/"):
                    if entry.is_dir():
                        continue
                    rel = name[len(root):]
                    if ".." in PurePosixPath(rel).parts or "\\" in rel:
                        raise ValueError("Unsafe shader asset path")
                    target = data / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with original.open(entry) as src, target.open("xb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                else:
                    with original.open(entry) as src, out.open(copy.copy(entry), "w", force_zip64=entry.file_size >= 2**31) as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
            out.writestr(root + "ExternalShaders", "1\n")
    romfs.identity(data / shader)
    with zipfile.ZipFile(slim) as out:
        if out.testzip() is not None:
            raise ValueError("Slim IPA failed its ZIP integrity check")
    image.rename(data / "romfs.img")


def main():
    private.require_dispatch()
    password = private.read_artifact_password()
    work = Path(os.environ["MK11_INPUT_DIR"])
    engine = Path("engine").resolve()
    sys.path.insert(0, str(engine / "dm/tools"))
    import romfs_image

    match = re.search(r'^#define DMSH_CHAIN "([0-9a-f]+)"$',
                      (engine / "dm/gfx/nvn/dmsh_chain.h").read_text(), re.M)
    if not match:
        raise ValueError("Missing shader chain ID")
    signing, data, output = [work / part for part in ("signing", "data", "encrypted")]
    for folder in (signing, data, output):
        folder.mkdir()
    image = work / "build/extract/v1703936/RomFS.img"
    slim = signing / "MortalKombat11-Slim.ipa"
    split(work / "game.ipa", image, romfs_image, match[1], slim, data)
    # Release build intermediates before writing the large encrypted asset ZIP.
    shutil.rmtree(work / "build")
    (work / "game.ipa").unlink()
    private.write_encrypted_zip(signing, output / "MK11-Slim-IPA.zip", password)
    private.write_encrypted_zip(data, output / "MK11-Game-Data.zip", password)
    size = slim.stat().st_size / (1024 * 1024)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        print(f"MK11 1.0.26 slim unsigned IPA: {size:.1f} MiB. Copy romfs.img and msl/ into the app’s Documents folder.", file=summary)


if __name__ == "__main__":
    main()
