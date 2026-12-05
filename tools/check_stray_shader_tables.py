"""Select Stray shader reference tables for the pinned, table-based IPA builder."""
import argparse
from pathlib import Path
import shutil

TABLES = ("shader_map.tsv", "shader_facts.tsv", "shader_pairs.tsv")
IDENTITY_KEYS = ("title_id", "program_id", "package", "build", "shader_versions")


def profile_identity(path):
    fields = {key: [] for key in IDENTITY_KEYS}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("\t")
        if key in fields:
            fields[key].append(value)
    if any(not values or not all(values) for values in fields.values()):
        raise ValueError(f"Incomplete shader reference identity in {path}")
    return {key: sorted(values) for key, values in fields.items()}


def stage(upstream, reference, output):
    source = reference if reference.exists() else upstream
    missing = [name for name in TABLES if not (source / name).is_file() or not (source / name).stat().st_size]
    if missing:
        raise ValueError(f"Stray 1.6.0 needs reference tables: {', '.join(missing)}. "
                         f"Place the matching game.tsv and all three tables in {reference}.")
    if profile_identity(source / "game.tsv") != profile_identity(upstream / "game.tsv"):
        raise ValueError("Shader reference title, package, shader version or module build IDs do not match Stray 1.6.0.")
    output.mkdir(parents=True, exist_ok=True)
    for name in TABLES:
        shutil.copyfile(source / name, output / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("upstream", "reference", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        stage(args.upstream, args.reference, args.output)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
