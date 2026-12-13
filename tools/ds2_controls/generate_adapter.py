"""Bind a disposable pinned V2 checkout to DS2 without editing Naruto files."""
from pathlib import Path
import gzip, sys

TITLE = "0100AD80208A8000"


def generate(directory, engine, tools):
    manifest = engine / "dm/games" / TITLE / "pso_manifest.tsv.gz"
    with gzip.open(manifest, "rt") as stream:
        rows = [line for line in stream if line.strip() and not line.startswith("#")]
    if not rows or any(row.split("\t")[0] not in {"R","C","M","G"} for row in rows):
        raise ValueError("Invalid DS2 NVN prewarm manifest")
    source = (directory / "naruto.py").read_text()
    source = source[:source.index("def import_gl(")] + source[source.index("def probe_result("):]
    for old, new in [
        ("01006CF00CF60000", TITLE),
        ("Storm 4 European base game", "Demon Slayer 2 base game"),
        ("    import gl_probe\n    gl_probe.apply(engine)", "    # NVN uses the pinned engine's native shader pipeline."),
        ("import_gl(Path.cwd(), tmp, tmp/'CapturedGL.zip')", "raise ValueError('DS2 requires NVN, not GL import')"),
        ("Storm 4 V2", "DS2 V2"),
    ]:
        if source.count(old) != 1:
            raise ValueError("Unexpected V2 adapter revision: " + old)
        source = source.replace(old, new)
    pair = (tools / "check_pair.py").read_text()
    begin = pair.index('        for name in ("gl_shaders.tsv"')
    end = pair.index("        menu =", begin)
    pair = pair[:begin] + """        if not any(i.filename.startswith(root + "msl/b-") and i.file_size and i.filename.endswith((".img", ".metallib")) for i in app.infolist()):
            raise ValueError("Missing NVN Metal library")
        if not any(i.filename.startswith(root) and i.filename.endswith('/shader_map.tsv') and i.file_size for i in app.infolist()):
            raise ValueError("Missing packaged NVN shader map")
""" + pair[end:]
    for name, content in [("ds2.py",source), ("ds2_pair.py",pair)]:
        compile(content, name, "exec")
        (directory / name).write_text(content)


if __name__ == "__main__":
    generate(*(Path(v).resolve() for v in sys.argv[1:]))
