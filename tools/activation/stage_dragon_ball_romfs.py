"""Separate the packed shaders and matched RomFS from an unsigned app archive.

The executable and its app assets stay in the IPA. No asset is translated or
modified: the data folder and IPA are a matched pair.
"""
import importlib.util
import os
import plistlib
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZIP_STORED, ZipFile


# Limits for the signing archive, not for total installed data. A slim
# build must fail closed if large data accidentally returns to Payload.
SLIM_COMPRESSED_MAX = 256 * 1024**2
SLIM_UNPACKED_MAX = 512 * 1024**2


def validate_slim_size(entries, archive_size):
    unpacked = sum(e.file_size for e in entries if not e.is_dir())
    if archive_size > SLIM_COMPRESSED_MAX:
        raise ValueError(f"Signing IPA exceeds {SLIM_COMPRESSED_MAX:,} bytes compressed")
    if unpacked > SLIM_UNPACKED_MAX:
        raise ValueError(f"Signing IPA exceeds {SLIM_UNPACKED_MAX:,} bytes unpacked")
    return unpacked


def load_romfs(engine):
    spec = importlib.util.spec_from_file_location(
        "romfs_image", engine / "dm/tools/romfs_image.py"
    )
    romfs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(romfs)
    return romfs


def safe_name(name):
    parts = PurePosixPath(name).parts
    if not parts or name.startswith('/') or '\\' in name or '..' in parts:
        raise ValueError("Unsafe archive path")
    return parts


def matched_romfs(romfs, expected, build):
    expected_fields = romfs.parse_identity(expected)
    for image in sorted(build.rglob("RomFS*.img")):
        if image.stat().st_size == expected_fields["size"] and romfs.same_identity(expected, romfs.identity(image)):
            return image
    raise ValueError("The matching RomFS image could not be found")


def stage(engine, ipa, build, output, destination):
    if output.exists() or destination.exists():
        raise ValueError("Output already exists")
    romfs = load_romfs(engine)
    with tempfile.TemporaryDirectory(prefix="split-assets-", dir=destination.parent) as work:
        work = Path(work)
        data = work / "data"
        data.mkdir()
        slim_path = work / "slim.ipa"
        with ZipFile(ipa) as archive:
            entries = archive.infolist()
            names = [member.filename for member in entries]
            parts = [safe_name(name) for name in names]
            roots = {p[1] for p in parts if len(p) >= 2 and p[0] == "Payload" and p[1].endswith(".app")}
            if len(roots) != 1 or len(set(names)) != len(names):
                raise ValueError("Expected one app and unique archive entries")
            app = f"Payload/{roots.pop()}"
            app_parts = tuple(app.split('/'))
            if any(p[:2] == app_parts and any(component.lower() in {"romfs", "romfs.img", "romfs_programs"} for component in p[2:]) for p in parts):
                raise ValueError("The IPA still contains bundled RomFS data")
            expected = archive.read(f"{app}/romfs.id").decode()
            info = plistlib.loads(archive.read(f"{app}/Info.plist"))
            if not archive.getinfo(f"{app}/Assets.car").file_size:
                raise ValueError("The IPA is missing its compiled artwork")
            executable = info.get("CFBundleExecutable", "")
            if not isinstance(executable, str) or not re.fullmatch(r"[^/\\]+", executable) or not archive.getinfo(f"{app}/{executable}").file_size:
                raise ValueError("Missing app executable")
            chain = info.get("DMChain", "")
            if not isinstance(chain, str) or not re.fullmatch(r"[A-Za-z0-9_]+", chain):
                raise ValueError("Missing or invalid shader chain")
            relative_shader = f"msl/b-{chain}.img"
            shader_name = f"{app}/{relative_shader}"
            shader_entries = [e for e in entries if e.filename.startswith(f"{app}/msl/") and not e.is_dir()]
            if len(shader_entries) != 1 or shader_entries[0].filename != shader_name:
                raise ValueError("Expected one packed shader image matching DMChain")
            shader = shader_entries[0]
            if stat.S_ISLNK(shader.external_attr >> 16):
                raise ValueError("Shader image is not a regular file")
            target = data / relative_shader
            target.parent.mkdir()
            with archive.open(shader) as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
            identity = romfs.identity(target)
            source_image = matched_romfs(romfs, expected, build)
            os.link(source_image, data / "romfs.img")
            with ZipFile(slim_path, "x") as slim:
                for entry in entries:
                    name = entry.filename
                    if name.startswith(f"{app}/msl/"):
                        continue
                    if name == f"{app}/ExternalShaders":
                        raise ValueError("Already externalized")
                    if entry.file_size >= 2**31:
                        raise ValueError(f"IPA entry exceeds installer limit: {name}")
                    with archive.open(entry) as incoming, slim.open(entry, "w") as outgoing:
                        shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
                slim.writestr(f"{app}/ExternalShaders", identity + "\n", compress_type=ZIP_STORED)
        with ZipFile(slim_path) as check:
            unpacked = validate_slim_size(check.infolist(), slim_path.stat().st_size)
            if bad := check.testzip():
                raise ValueError(f"Invalid IPA member: {bad}")
            assert not any(n.startswith(f"{app}/msl/") for n in check.namelist())
            assert romfs.same_identity(check.read(f"{app}/ExternalShaders").decode(), romfs.identity(target))
        os.replace(data, destination)
        os.replace(slim_path, output)
        print(f"Signing IPA: {output.stat().st_size:,} bytes (previous {ipa.stat().st_size:,})")
        print(f"Signing IPA unpacked: {unpacked:,} bytes (additional installation space is required by iOS)")
        print(f"Matching ROM: {(destination / 'romfs.img').stat().st_size:,} bytes")
        print(f"Matching shader image: {(destination / relative_shader).stat().st_size:,} bytes")


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
