"""Verify the slim IPA and export the exact RomFS expected by it."""
import importlib.util
import os
from pathlib import Path
import sys
from zipfile import ZipFile


def stage(engine, ipa, build, destination):
    spec = importlib.util.spec_from_file_location(
        "romfs_image", engine / "dm/tools/romfs_image.py"
    )
    romfs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(romfs)

    with ZipFile(ipa) as archive:
        names = [Path(name).parts for name in archive.namelist()]
        roots = {parts[1] for parts in names
                 if len(parts) >= 2 and parts[0] == "Payload" and parts[1].endswith(".app")}
        if len(roots) != 1:
            raise SystemExit("Expected exactly one app in the IPA")
        app = f"Payload/{roots.pop()}"
        if any(parts[:2] == tuple(app.split("/")) and
               any(component.lower() in {"romfs", "romfs.img", "romfs_programs"}
                   for component in parts[2:]) for parts in names):
            raise SystemExit("The IPA still contains bundled RomFS data")
        expected = archive.read(f"{app}/romfs.id").decode()
        if not archive.getinfo(f"{app}/Assets.car").file_size:
            raise SystemExit("The IPA is missing its compiled artwork")
        largest = max(archive.infolist(), key=lambda entry: entry.file_size)
        if largest.file_size >= 2**31:
            raise SystemExit(f"IPA entry exceeds installer limit: {largest.filename}")

    expected_fields = romfs.parse_identity(expected)
    for image in sorted(build.rglob("RomFS*.img")):
        if image.stat().st_size != expected_fields["size"]:
            continue
        if romfs.same_identity(expected, romfs.identity(image)):
            if destination.exists():
                raise SystemExit(f"Output already exists: {destination}")
            os.link(image, destination)
            print(f"Matched {image.name}: {destination.stat().st_size:,} bytes")
            return
    raise SystemExit("The matching RomFS image could not be found")


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
