"""Apply reviewed Thai dialogue to the English message tables from a Z-A export."""
import hashlib
import json
import re
import sys
from pathlib import Path

import za_formats
import za_modding


def translate(dat, tbl, edits):
    if not za_formats.is_msg_dat(dat):
        raise ValueError("Unrecognized message table")
    original = za_formats.decode_msg(dat)
    result = list(original)
    labels = za_formats.parse_tbl(tbl)
    if len(original) != len(labels) or len(labels) != len(set(labels)):
        raise ValueError("Missing or duplicate message labels")
    position = {label: i for i, label in enumerate(labels)}
    for label, edit in edits.items():
        idx = position[label]
        source = original[idx]
        if hashlib.sha256(source.encode()).hexdigest() != edit["source_sha256"]:
            raise ValueError(f"Source text changed at {label}")
        target = edit["th"]
        controls = r"\[.*?\]|\\[cr]"
        if re.findall(controls, source) != re.findall(controls, target):
            raise ValueError(f"Control codes differ at {label}")
        result[idx] = target
    rebuilt = za_modding.encode_msg(result, dat)
    if za_formats.decode_msg(rebuilt) != result:
        raise ValueError("Rebuilt messages failed verification")
    return rebuilt


def main(english, output, catalog):
    pending = {}
    for table, edits in json.loads(catalog.read_text(encoding="utf-8")).items():
        src = english / table
        dst = output / "ik_message/dat/English" / (table + ".dat")
        pending[dst] = translate(src.with_suffix(".dat").read_bytes(),
                                 src.with_suffix(".tbl").read_bytes(), edits)
    for dst, blob in pending.items():
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(blob)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Usage: apply_text.py ENGLISH_DIR ROMFS_OUTPUT THAI_JSON")
    main(*(Path(arg) for arg in sys.argv[1:]))
