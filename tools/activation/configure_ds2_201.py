"""Configure a pinned DS2 2.01 checkout without changing the shader tables."""
import argparse
from pathlib import Path
import subprocess

PIN = "1f7f8e2e2a60bc554a72f6578e56dc6ed213de68"
TITLE = "0100AD80208A8000"
VERSION = "v1114112"
BUILD_ID = "23f5e6c535c45844a242b4f0bb62bd2d"
CHAIN = "7cf731e5827a"
PRESETS = {"smooth-30": (30, 540), "balanced-30": (30, 720),
           "experimental-60": (60, 540)}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one source anchor: {old[:100]!r}")
    return text.replace(old, new, 1)


def configure(engine: Path, preset: str):
    fps, height = PRESETS[preset]
    profile = engine / "dm/games" / TITLE
    table = profile / "game.tsv"
    original = table.read_text()
    expected = {
        "title_id": TITLE, "package": VERSION, "shader_versions": VERSION,
        "romfs_marker": "APK2/Content/Paks/pakchunk0-Switch.ucas",
        "depth_mode": "zero", "fps_target": "60",
    }
    fields = {row.split("\t", 1)[0]: row.split("\t", 1)[1]
              for row in original.splitlines() if "\t" in row and not row.startswith("#")}
    for key, value in expected.items():
        if fields.get(key) != value:
            raise ValueError(f"Unexpected upstream profile field: {key}")
    if fields.get("build", "").split("\t")[:3] != [VERSION, "2.01", f"main={BUILD_ID}"]:
        raise ValueError("Unexpected 2.01 build ID")
    if (profile / "pso_manifest.tsv.gz").stat().st_size == 0:
        raise ValueError("Missing upstream pipeline prewarm seed")
    chain = (engine / "dm/gfx/nvn/dmsh_chain.h").read_text()
    if f'#define DMSH_CHAIN "{CHAIN}"' not in chain:
        raise ValueError("Unexpected shader chain")
    # Change only the default frame-rate policy. Keep the upstream shader inputs,
    # memory layout, depth mode, and version selection intact.
    updated_profile = replace_once(original, "fps_target\t60\n", f"fps_target\t{fps}\n")

    settings = engine / "dm/games/settings.tsv"
    defaults = {"DM_FPS_TARGET": str(fps), "DM_OPMODE": "0",
                "DM_FRAMEGEN": "0", "DM_PRESENT_UPSCALE": "off",
                "DM_HDR": "0", "DM_SHOW_FPS": "1", "DM_PSO_MTL4": "0"}
    seen = set()
    rows = []
    for line in settings.read_text().splitlines():
        cols = line.split("\t")
        if cols[0] in defaults:
            if cols[0] in seen or len(cols) < 7:
                raise ValueError(f"Unexpected settings row: {cols[0]}")
            seen.add(cols[0])
            cols[3] = defaults[cols[0]]
            if cols[0] == "DM_FPS_TARGET":
                cols[2] = "30=30 fps,60=60 fps (experimental)"
            line = "\t".join(cols)
        rows.append(line)
    if seen != defaults.keys():
        raise ValueError("Missing required native runtime settings")
    extra = [
        ("DM_OUTPUT_SCALE", "choice",
         "0=Native,480=480p,540=540p,720=720p,1080=1080p", str(height),
         "platform:ios", "Game", "Output resolution",
         "Limits the displayed drawable, not the game's internal 3D resolution.", "level=basic"),
        ("DM_NO_BC_ASTC", "choice", "all=ASTC (BC1-3),bc1=ASTC (BC1),0=Decode BC",
         "all", "platform:ios&gfxapi:nvn", "Performance", "Texture compatibility",
         "ASTC reduces texture memory on devices without BC support."),
        ("DM_NVN_MEM_PRESSURE", "choice", "1=Trim on warning,2=Trim on critical",
         "1", "platform:ios&gfxapi:nvn", "Performance", "Memory pressure",
         "Early trimming may require reloading resources."),
    ]
    for row in extra:
        if any(line.startswith(row[0] + "\t") for line in rows):
            raise ValueError(f"Unexpected duplicate setting: {row[0]}")
        rows.append("\t".join(row))

    # Rebase the previous output-only scaling behavior onto the current iOS view.
    # No game render targets or shaders are replaced.
    front = engine / "dm/ios/Sources/front_ios.m"
    source = front.read_text()
    source = replace_once(source, "#include <errno.h>\n",
                          "#include <errno.h>\n#include <math.h>\n#include <stdlib.h>\n")
    anchor = "    l.contentsScale = scale;\n    screen_refresh();"
    source = replace_once(source, anchor, """    const char *quality = getenv("DM_OUTPUT_SCALE");
    int cap = quality ? atoi(quality) : 0;
    CGFloat shortSide = MIN(self.bounds.size.width, self.bounds.size.height);
    if ((cap == 480 || cap == 540 || cap == 720 || cap == 1080) && shortSide > 0)
        scale = MIN(scale, cap / shortSide);
    l.contentsScale = scale;
    screen_refresh();""")
    source = replace_once(source,
        "    CGSize px = CGSizeMake(self.bounds.size.width * l.contentsScale, self.bounds.size.height * l.contentsScale);",
        """    CGSize px = CGSizeMake(round(self.bounds.size.width * scale), round(self.bounds.size.height * scale));
    if (px.width < 1 || px.height < 1) return;""")
    source = replace_once(source, "    if (!env || !g_root.game) return false;\n",
        """    if (!env || !g_root.game) return false;
    if (!strcmp(env, "DM_OUTPUT_SCALE")) {
        if (value) {
            [g_root.game setNeedsLayout];
            if (g_tv) [g_tv.rootViewController.view setNeedsLayout];
            LOG("front end: output resolution %s (in-game menu)", value);
        }
        return true;
    }
""")
    table.write_text(updated_profile)
    settings.write_text("\n".join(rows) + "\n")
    front.write_text(source)
    print(f"DS2 2.01 source profile: {preset}, {fps} FPS, {height}p output, handheld, ASTC, early memory trim")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", type=Path)
    parser.add_argument("preset", choices=PRESETS)
    args = parser.parse_args()
    head = subprocess.check_output(["git", "-C", str(args.engine), "rev-parse", "HEAD"], text=True).strip()
    if head != PIN:
        raise SystemExit(f"Unexpected engine revision: {head}")
    configure(args.engine, args.preset)


if __name__ == "__main__":
    main()
