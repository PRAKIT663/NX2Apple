"""Embed the editable JSON verbatim in the standalone shell."""
import json
from pathlib import Path
import sys


def preset_bytes():
    source = Path(__file__).with_name("bomberman-a16.json")
    return json.dumps(json.loads(source.read_text()), ensure_ascii=True, separators=(",", ":")).encode("ascii")


if __name__ == "__main__":
    Path(sys.argv[1]).write_text("static const char bmPresetJSON[] = " + json.dumps(preset_bytes().decode()) + ";\n")
