"""Export the BOMBERMAN S2Arm standalone trial using the release launcher's job API."""
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from tools.build_private_game_ipa import load_aes_zip, read_artifact_password, write_encrypted_zip

ROOT = Path(os.environ["BOMBERMAN_INPUT_DIR"]).resolve()


def build():
    resources = Path(os.environ["S2ARM_RESOURCES"])
    engine = resources / "Engine"
    jobs = engine / "pack/jobs/main.py"
    python = resources / "Runtime/python/bin/python3"
    library = ROOT / "library"
    common = dict(schema=1, privateRoot=str(ROOT / "private"), library=str(library),
                  resources=str(resources), engineDir=str(engine), engineBundle=str(engine),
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
            raise SystemExit(f"S2Arm {operation} failed (exit {status}, diagnostic codes {codes})")
        return result["result"]

    model_table = dict(row.split("\t") for row in (engine / "pack/gpu_models.tsv").read_text().splitlines()
                       if not row.startswith("#") and row.count("\t") == 1)
    target = dict(productType="iPhone15,4", model="iPhone 15", gpuArch=model_table["iPhone15,4"], os=27)
    common["libraryId"] = run("setup")["libraryId"]
    run("keys", path=str(ROOT / "prod.keys"))
    packages = sorted((ROOT / "packages").glob("*.nsp"))
    run("import", paths=[str(path) for path in packages])
    games = json.loads((library / "catalog.json").read_text())["games"]
    if len(games) != 1:
        raise SystemExit("Expected one game plus its optional matching update.")
    game = games[0]
    names = [str(game.get(field) or "") for field in ("name", "englishName", "display")]
    normalized = [re.sub(r"[^a-z0-9]", "", name.casefold()) for name in names]
    if "superbombermanr2" not in normalized and not any("スーパーボンバーマンＲ２" in name or "スーパーボンバーマン R 2" in name for name in names):
        raise SystemExit("Package title does not identify Super Bomberman R 2.")
    kinds = sorted(p["type"] for p in game["packages"])
    expected = ["base", "update"] if len(packages) == 2 else ["base"]
    if kinds != expected:
        raise SystemExit("Imported package types do not match the supplied files.")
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
                if not any(re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", p) for p in ipa.namelist()) or ipa.testzip():
                    raise SystemExit("Invalid IPA contents")
        dest = ROOT / "stage" / group
        dest.mkdir(parents=True, exist_ok=True)
        os.link(path, dest / path.name)
        print(f"Verified {suffix}: {path.stat().st_size} bytes")
    preset = Path(__file__).with_name("bomberman-a16.json")
    import shutil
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
        path = dest / f"BOMBERMAN-S2Arm-{group}.zip"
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
