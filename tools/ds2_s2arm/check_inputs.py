"""Check the supplied Demon Slayer 2 files and the private S2Arm import catalog."""
import argparse
import json
from pathlib import Path

BASE_ID = "0100AD80208A8000"
UPDATE_ID = "0100AD80208A8800"
UPDATE_VERSION = 1114112
KAIGAKU_ID = "0100AD80208A9007"

SOURCES = {
    "base": "Demon Slayer -Kimetsu no Yaiba- The Hinokami Chronicles 2 [BASE][0100AD80208A8000][v0].NSP",
    "update": "Demon Slayer -Kimetsu no Yaiba- The Hinokami Chronicles 2 Switch NSP Update v1114112.nsp",
    "kaigaku": "Demon Slayer Kimetsu no Yaiba the Hinokami Chronicles 2 [DLC Kaigaku Character Pack] [0100AD80208A9007][v0].rar",
    "dlc_pack": "Demon Slayer Kimetsu no Yaiba The Hinokami Chronicles 2 Switch (12)DLC NSP.rar",
    "akaza": "Akaza Infinity Castle Character Pack DLC.rar",
}


def check_folder(folder):
    for role, name in SOURCES.items():
        path = folder / name
        if not path.is_file():
            raise ValueError(f"{role}: expected file is missing")
        with path.open("rb") as reader:
            header = reader.read(8)
        if role in {"base", "update"}:
            valid = header.startswith(b"PFS0")
        else:
            valid = header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00"))
        if not valid:
            raise ValueError(f"{role}: unexpected archive header")


def check_catalog(catalog):
    games = catalog["games"]
    if len(games) != 1 or games[0]["id"].upper() != BASE_ID:
        raise ValueError("Expected one game matching the Demon Slayer 2 base ID")
    base_seen = False
    update_versions = set()
    dlc_ids = set()
    for pkg in games[0]["packages"]:
        kind = pkg["type"]
        tid = pkg["titleId"].upper()
        if pkg["baseId"].upper() != BASE_ID:
            raise ValueError("Package belongs to a different game")
        if kind == "base" and tid == BASE_ID and pkg["version"] == 0:
            base_seen = True
        elif kind == "update" and tid == UPDATE_ID:
            update_versions.add(pkg["version"])
        elif kind == "dlc":
            dlc_ids.add(tid)
        else:
            raise ValueError("Unexpected package in Demon Slayer 2 catalog")
    if not base_seen or update_versions != {UPDATE_VERSION}:
        raise ValueError("Expected base v0 and update v1114112")
    if KAIGAKU_ID not in dlc_ids:
        raise ValueError("The catalog is missing the supplied Kaigaku title ID")
    return sorted(dlc_ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--folder", type=Path)
    group.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    try:
        if args.folder:
            check_folder(args.folder)
            print("Located the five expected source files and checked their container headers")
        else:
            dlc = check_catalog(json.loads(args.catalog.read_text()))
            print(f"Imported {BASE_ID} update v{UPDATE_VERSION}, {len(dlc)} distinct DLC title IDs:", *dlc)
    except (KeyError, ValueError) as error:
        raise SystemExit(str(error)) from None
