"""Apply Dragon Ball iPhone touch artwork, renderer diagnostics and launcher defaults."""
import argparse
import json
from shutil import copyfile
from pathlib import Path
import subprocess


def apply(engine):
    settings = engine / "dm/games/settings.tsv"
    rows = settings.read_text(encoding="utf-8").splitlines(keepends=True)
    matches = [i for i, row in enumerate(rows) if row.startswith("DM_FPS_TARGET\t")]
    if len(matches) != 1:
        raise SystemExit("Expected one Frame rate setting")
    index = matches[0]
    fields = rows[index].split("\t")
    if fields[3] not in ("DM_GAME_FPS_TARGET", "30|DM_GAME_FPS_TARGET"):
        raise SystemExit("Unexpected Frame rate default")
    fields[3] = "30|DM_GAME_FPS_TARGET"
    rows[index] = "\t".join(fields)

    index = next(i for i, line in enumerate(rows) if line.startswith("DM_OPMODE\t"))
    fields = rows[index].split("\t")
    if fields[3] not in ("DM_GAME_OPMODE", "0|DM_GAME_OPMODE"):
        raise SystemExit("Unexpected Console mode default")
    fields[3] = "0|DM_GAME_OPMODE"
    rows[index] = "\t".join(fields)

    index = next(i for i, line in enumerate(rows) if line.startswith("DM_NVN_ANISO\t"))
    fields = rows[index].split("\t")
    fields[4] = "gfxapi:nvn"
    fields[7] = "Makes angled textures sharper. Higher levels can cost GPU time on iPhone.\n"
    rows[index] = "\t".join(fields)

    additions = {
        "DM_PRESENT_UPSCALE": (
            "DM_OUTPUT_SCALE\tchoice\t0=Native,540=540p,720=720p,1080=1080p\t720\tplatform:ios\tGame\t"
            "Output resolution\tReduces the final Metal output size. Internal game resolution follows Console mode.\tlevel=basic\n"
        ),
        "DM_FPS_HOLD": (
            "DM_NVN_MEM_PRESSURE\tchoice\t1=Trim early,2=Trim at critical pressure\t1\tplatform:ios&gfxapi:nvn\tPerformance\t"
            "Memory pressure\tReleases unused renderer resources when iOS reports memory pressure. Early trimming can cause brief reloads.\n"
        ),
        "DM_TOUCH_HAPTICS": (
            "DM_TOUCH_OPACITY\tchoice\t0=100%,3=75%,2=55%,1=35%\t0\tplatform:ios\tControls\t"
            "Touch control opacity\tSets how much of the game is visible through the touch overlay.\n"
        ),
    }
    for anchor, row in additions.items():
        if row in rows:
            continue
        index = next(i for i, line in enumerate(rows) if line.startswith(anchor + "\t"))
        rows.insert(index, row)

    command = ["git", "-C", str(engine), "apply"]
    pending = []
    for name in ("combat-touch-icons.patch", "bc-writeback-diagnostic.patch", "ios-output-resolution.patch", "ios-graphics-presets.patch"):
        patch = Path(__file__).resolve().with_name(name)
        already_applied = subprocess.run(
            [*command, "--reverse", "--check", str(patch)], capture_output=True
        ).returncode == 0
        if not already_applied:
            pending.append(str(patch))
    if pending:
        subprocess.run([*command, "--check", *pending], check=True)
        subprocess.run([*command, *pending], check=True)
    catalog = engine / "dm/ios/Sources/DragonBallControls.xcassets"
    catalog.mkdir(parents=True, exist_ok=True)
    info = {"author": "xcode", "version": 1}
    (catalog / "Contents.json").write_text(json.dumps({"info": info}) + "\n", encoding="utf-8")
    sources = Path(__file__).with_name("dragon-ball-controls")
    for source in sorted(sources.glob("*.png")):
        imageset = catalog / f"DragonBall{source.stem}.imageset"
        imageset.mkdir(exist_ok=True)
        copyfile(source, imageset / source.name)
        (imageset / "Contents.json").write_text(json.dumps({
            "images": [{"filename": source.name, "idiom": "universal", "scale": "1x"}],
            "info": info,
        }, indent=2) + "\n", encoding="utf-8")
    settings.write_text("".join(rows), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    apply(parser.parse_args().engine)
