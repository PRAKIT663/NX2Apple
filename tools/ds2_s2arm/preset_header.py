"""Embed the editable JSON verbatim in the standalone shell."""
import json
import os
from pathlib import Path
import sys


def preset_bytes():
    source = Path(__file__).with_name("ds2-a16.json")
    return json.dumps(json.loads(source.read_text()), ensure_ascii=True, separators=(",", ":")).encode("ascii")


def render_profile():
    value = os.environ.get("DS2_RENDER_PROFILE", "engine")
    if value not in ("engine", "re4-a16"):
        raise ValueError(f"Unknown DS2 render profile: {value}")
    return value


def render_marker(profile):
    return f"ds2-render-default:{profile}"


if __name__ == "__main__":
    profile = render_profile()
    Path(sys.argv[1]).write_text(
        f"#define DS2_DEFAULT_RE4 {int(profile == 're4-a16')}\n"
        f"#define DS2_RENDER_MARKER {json.dumps(render_marker(profile))}\n"
        "static const char bmPresetJSON[] = " + json.dumps(preset_bytes().decode()) + ";\n"
    )
