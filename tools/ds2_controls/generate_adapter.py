"""Generate ds2.py next to the pinned V2 adapter without editing the original."""
from pathlib import Path
import sys

TITLE = "0100AD80208A8000"


def generate(directory):
    source = (directory / "naruto.py").read_text()
    for old, new in [
        ("01006CF00CF60000", TITLE),
        ("Storm 4 European base game", "Demon Slayer 2 base game"),
        ("engine/'dm/games/01003F800CF5C000/gl_capture.tsv'", "engine/'dm/games'/TITLE/'gl_capture.tsv'"),
        ("if len(want) != 387:", "if not want:"),
        ("Unexpected manifest", "Empty DS2 GL manifest"),
    ]:
        if source.count(old) != 1:
            raise ValueError("Unexpected V2 adapter revision: " + old)
        source = source.replace(old, new)
    target = directory / "ds2.py"
    compile(source, str(target), "exec")
    target.write_text(source)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
