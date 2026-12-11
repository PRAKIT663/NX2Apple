"""Apply the verified US-English patch to a freshly extracted, disposable build image."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import zipfile

from backports import zstd

PATCH_SHA = "3c3659e4ce4866a7027b482724891218d36c7f7d757b852e1a523029109e88f6"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def apply(image, patch_zip):
    sys.path.insert(0, str(Path.cwd() / "dm/tools"))
    from romfs import Image
    if digest(patch_zip.read_bytes()) != PATCH_SHA:
        raise ValueError("Wrong Thai patch ZIP or an HTML download page")
    with zipfile.ZipFile(patch_zip) as z:
        html = z.read("Smash-Thai-Patcher.html").decode()
    marker = "\nconst pack="
    pack, _ = json.JSONDecoder().raw_decode(html.split(marker, 1)[1])
    meta = pack["meta"]
    img = Image(image)
    start, size, _, _, kind, damaged = img.entry(img.find("data.arc"))
    if kind != 1 or damaged or size != meta["size"]:
        raise ValueError("Wrong or damaged Smash archive")
    with image.open("r+b") as f:
        def read(pos, length):
            if not 0 <= pos <= size - length:
                raise ValueError("Patch outside data.arc")
            f.seek(start + pos)
            data = f.read(length)
            if len(data) != length:
                raise ValueError("Short image read")
            return data
        if digest(read(0, 56)) != meta["header"] or digest(read(meta["tableAt"], meta["tableBytes"])) != meta["tableSha"]:
            raise ValueError("Requires original Smash Ultimate 13.0.5 archive")
        for item in meta["files"]:
            data = read(item["at"], item["size"])
            if item["compressed"]:
                data = zstd.decompress(data)
            if len(data) != item["plain"] or digest(data) != item["sha"]:
                raise ValueError("Unexpected original message: " + item["name"])
        for part in pack["parts"]:
            data = base64.b64decode(part["data"], validate=True)
            if digest(data) != part["sha"] or not 0 <= part["at"] <= size - len(data):
                raise ValueError("Invalid replacement bytes")
            f.seek(start + part["at"])
            f.write(data)
        f.flush()
        os.fsync(f.fileno())
        for part in pack["parts"]:
            if digest(read(part["at"],len(base64.b64decode(part["data"])))) != part["sha"]:
                raise ValueError("Could not verify patched image")
    print("Verified 13 original messages and the Thai replacement ranges", flush=True)


if __name__ == "__main__":
    apply(Path(sys.argv[1]), Path(sys.argv[2]))
