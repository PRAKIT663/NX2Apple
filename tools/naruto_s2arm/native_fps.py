"""Optional guest display cadence for the tested Storm 4 executable."""
import re
from pathlib import Path

PATCH_ID = "fps:naruto-native-cadence"
BUILD_ID = "d3016fc0c0402dfb70fba6b826ea772f"
TITLE_IDS = {"01006CF00CF60000", "010084D00CF5E000"}

# seedds/nxnative 9cc58875, dm/games/01003F800CF5C000/patches.py.
# Both display waits must change together. Preserve the guest content rate.
DISPLAY_WAITS = (
    (0x2B4, "fdc9e28f7c7ab2f6e5ebc14db0a429e98b20ec08d629f0dea9b8bb16698dd5a6",
     0x118, "2809c81a", "28008052"),
    (0x48, "2fef4323f1759fba58c8e9e0711f7cb0e296d460758eed8bd04768ee4eaa3e54",
     0x28, "2409c81a", "24008052"),
)


def matched_writes(image):
    writes = []
    for size, digest, offset, original, replacement in DISPLAY_WAITS:
        site = image.locate(size, [digest]) + offset
        if image.image[site:site + 4] != bytes.fromhex(original):
            raise ValueError("Naruto display instruction mismatch")
        writes.append((site, bytes.fromhex(replacement)))
    return writes


def reviewed_build(build):
    # The reference keys its fingerprints by the first 16 bytes of the NSO build ID.
    return bool(re.fullmatch(BUILD_ID + r"(?:[0-9a-f]{2}){0,16}", build.lower()))


def cadence_units(entries, exefs, read_segments, read_title, read_build):
    main = Path(exefs) / "main"
    if read_title(main.with_name("main.npdm")) not in TITLE_IDS or not reviewed_build(read_build(main)):
        raise ValueError("Unrecognized Naruto build for native 60 FPS")
    from nso_match import Image

    _, segments = read_segments(main)
    data = bytearray(max(base + len(segment) for base, segment in segments))
    for base, segment in segments:
        data[base:base + len(segment)] = segment
    text_base, text = segments[0]
    writes = matched_writes(Image(data, text_base + len(text)))
    retained = [entry for entry in entries if not entry["id"].startswith("fps:")]
    retained.append(dict(id=PATCH_ID, module="main", cat="fps", name="Storm 4 native display cadence",
                         license="", path="naruto/display-cadence", base="", writes=writes,
                         meta=dict(fps=60, romfs=0)))
    return retained


def verify_table(table):
    rows = [line.split("\t") for line in table.splitlines() if line.startswith("fps:")]
    if len(rows) == 1:
        row = rows[0]
        if (len(row) >= 10 and row[:2] == [PATCH_ID, "main"] and row[2].isdigit()
                and int(row[2]) < 64 and row[7:10] == ["", "0", "60"]):
            return
    raise ValueError("Expected one optional native 60 FPS unit in the exported game")
