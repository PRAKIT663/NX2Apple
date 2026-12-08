"""Export the NARUTO S2Arm standalone trial using the release launcher's job API."""
import json
import os
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

from tools.naruto_s2arm.preset_header import preset_bytes
from tools.naruto_s2arm.native_fps import verify_table
from tools.naruto_s2arm.skin_header import SKINS, sprite
from tools.build_private_game_ipa import load_aes_zip, read_artifact_password, write_encrypted_zip

ROOT = Path(os.environ["NARUTO_INPUT_DIR"]).resolve()


def report_package_diagnostics(result):
    patterns = {
        "Unrecognized Naruto build": "unrecognized-game-build",
        "Naruto display instruction mismatch": "display-instruction-mismatch",
        "matching functions (need exactly one)": "display-function-match-failed",
        "cannot read function boundaries": "unreadable-function-boundaries",
        "undecodable function": "undecodable-game-function",
        "No module named": "missing-python-module",
        "No space left on device": "runner-disk-full",
        "MemoryError": "runner-memory-exhausted",
        "社区补丁出表出错": "patch-table-generation-failed",
        "没报告本轮交付的 IPA": "exported-ipa-missing",
        "main.npdm": "mentions-game-manifest",
        "资源包缺清单": "resource-manifest-missing",
    }
    tags = set()
    def classify(line):
        tags.update(label for pattern, label in patterns.items() if pattern in line)

    classify(json.dumps((result or {}).get("diagnostics", []), ensure_ascii=False))
    for log in (ROOT / "private").rglob("*-ipa.log"):
        with log.open(errors="replace") as reader:
            for line in reader:
                classify(line)
    print("IPA diagnostic classifications:", ", ".join(sorted(tags)) or "unclassified", flush=True)


def build():
    resources = Path(os.environ["S2ARM_RESOURCES"])
    engine = resources / "Engine"
    jobs = engine / "pack/jobs/main.py"
    python = resources / "Runtime/python/bin/python3"
    library = ROOT / "library"
    common = dict(schema=1, privateRoot=str(ROOT / "private"), library=str(library),
                  resources=str(resources), engineDir=str(engine), engineBundle=str(engine),
                  shellDir=os.environ["NARUTO_SHELL"],
                  developerDir=os.environ["DEVELOPER_DIR"], uiLanguage="en")
    def run(operation, **args):
        request = ROOT / "request.json"
        request.write_text(json.dumps(dict(common, operation=operation, jobId=operation, **args)))
        print(f"Starting S2Arm {operation}", flush=True)
        env = dict(os.environ, S2A_BANNER_FETCH="0", PYTHONDONTWRITEBYTECODE="1")
        result = None
        with (ROOT / f"{operation}.stderr").open("w") as stderr:
            with subprocess.Popen([python, jobs, "run", "--request", request], env=env,
                                  stdout=subprocess.PIPE, stderr=stderr, text=True) as process:
                for line in process.stdout:
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    if event.get("type") == "stage":
                        print(f"{operation}: {event.get('stage', '')}", flush=True)
                    if event.get("type") == "result":
                        result = event
                status = process.wait()
        if status or not result or result.get("state") != "succeeded":
            codes = [d.get("code", "") for d in (result or {}).get("diagnostics", [])]
            if operation == "ipa":
                report_package_diagnostics(result)
            if operation == "import":
                # Emit only recognized reader classifications, never raw package data or logs.
                known = {"hash_mismatch", "ticket_missing", "keys_missing", "keys_wrong",
                         "disk_full", "content_damaged", "content_truncated"}
                tags = set()
                for log in (ROOT / "private").rglob("*inspect.log"):
                    with log.open(errors="replace") as reader:
                        for line in reader:
                            tags.update(known.intersection(re.findall(r"【原因 ([a-z_]+)】", line)))
                if tags:
                    print("Reader diagnostics: " + ", ".join(sorted(tags)), flush=True)
            raise SystemExit(f"S2Arm {operation} failed (exit {status}, diagnostic codes {codes})")
        return result["result"]

    model_table = dict(row.split("\t") for row in (engine / "pack/gpu_models.tsv").read_text().splitlines()
                       if not row.startswith("#") and row.count("\t") == 1)
    target = dict(productType="iPhone15,4", model="iPhone 15", gpuArch=model_table["iPhone15,4"], os=27)
    common["libraryId"] = run("setup")["libraryId"]
    run("keys", path=str(ROOT / "prod.keys"))
    packages = sorted((ROOT / "packages").iterdir())
    run("import", paths=[str(p) for p in packages])
    games = json.loads((library / "catalog.json").read_text())["games"]
    if len(games) != 1 or games[0]["id"].upper() not in {"01006CF00CF60000", "010084D00CF5E000"}:
        raise SystemExit("Packages must match one Road to Boruto title.")
    game = games[0]
    kinds = [p["type"] for p in game["packages"]]
    if not {"base","dlc","update"} <= set(kinds):
        raise SystemExit("Missing base, update or matching DLC.")
    print("Verified game/update/DLC:", game["id"], game.get("display"), kinds.count("dlc"))
    game_id = game["id"].upper()
    print(f"Verified title {game_id}, device target {target['gpuArch']}, iOS 27")
    run("layoutSet", gameId=game_id, layout="standalone")
    run("ipa", gameId=game_id, target=target, docked=False)
    export = run("install", gameId=game_id, mode="export", sign="none", target=target)
    if export.get("layout") != "standalone":
        raise SystemExit("S2Arm did not export a standalone app.")
    for key, group, suffix in [("ipaPath", "IPA", ".ipa"), ("s2armPath", "Game-Data", ".s2arm"),
                               ("resourcePath", "Game-Data", ".img")]:
        path = Path(export[key]).resolve(strict=True)
        if not path.is_relative_to(library) or path.suffix.lower() != suffix or not path.stat().st_size:
            raise SystemExit(f"Invalid export for {key}")
        if suffix == ".ipa":
            with zipfile.ZipFile(path) as ipa:
                infos = [p for p in ipa.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", p)]
                if len(infos) != 1 or ipa.testzip():
                    raise SystemExit("Invalid IPA contents")
                info = infos[0]
                app = info.rsplit("/", 1)[0]
                table = f"{app}/Games/{game_id}/cpatch.tsv"
                verify_table(ipa.read(table).decode("utf-8"))
                binary_name = plistlib.loads(ipa.read(info))["CFBundleExecutable"]
                binary = ipa.read(info.rsplit("/", 1)[0] + "/" + binary_name)
                for marker in (b"NarutoActivation", b"openAuthorizedScene:options:", b"naruto-storm-4-a16",
                               b"NarutoNativeCadenceV1", b"PortThaiHome", b"PortThaiLayoutEditor", b"bmDpadAt:", b"changeOutputHeight:", b"NarutoOutputHeight", b"NarutoTextureCompatibility", b"mods.toggle.", preset_bytes(),
                               *(sprite(name) for name in SKINS.values())):
                    if marker not in binary:
                        raise SystemExit("Exported executable is missing the Naruto gate or arcade controls")
                print("Verified Naruto activation gate, pre-game menu, layout editor, six reference sprites and embedded layout in the exported IPA")
        dest = ROOT / "stage" / group
        dest.mkdir(parents=True, exist_ok=True)
        os.link(path, dest / path.name)
        print(f"Verified {suffix}: {path.stat().st_size} bytes")
    preset = Path(__file__).with_name("naruto-a16.json")
    shutil.copyfile(preset, ROOT / "stage" / "IPA" / preset.name)
    guide = preset.with_name("A16-settings.txt")
    shutil.copyfile(guide, ROOT / "stage" / "IPA" / guide.name)
    # Exported files are hard-linked in stage. Release intermediate disk space before encryption.
    for name in ("packages", "private", "library"):
        shutil.rmtree(ROOT / name)
    (ROOT / "prod.keys").unlink(missing_ok=True)


def encrypt():
    password = read_artifact_password()
    dest = ROOT / "encrypted"
    dest.mkdir()
    for group in ("IPA", "Game-Data"):
        source = ROOT / "stage" / group
        path = dest / f"NARUTO-S2Arm-{group}.zip"
        write_encrypted_zip(source, path, password)
        with load_aes_zip().AESZipFile(path) as archive:
            archive.setpassword(password)
            for member in archive.infolist():
                with archive.open(member) as stream:
                    while stream.read(8 << 20):
                        pass
        print(f"Verified encrypted {group}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    {"build": build, "encrypt": encrypt}[sys.argv[1]]()
