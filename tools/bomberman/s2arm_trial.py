"""Export the BOMBERMAN S2Arm standalone trial using the release launcher's job API."""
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

from tools.bomberman.preset_header import preset_bytes
from tools.bomberman.skin_header import SKINS, sprite
from tools.build_private_game_ipa import load_aes_zip, read_artifact_password, write_encrypted_zip

ROOT = Path(os.environ["BOMBERMAN_INPUT_DIR"]).resolve()


def unpack_rar(path):
    import libarchive
    from libarchive.exception import ArchiveError

    extracted = path.with_suffix(".unpacked")
    found = False
    try:
        with libarchive.file_reader(str(path)) as archive:
            for entry in archive:
                member = Path(os.fsdecode(entry.pathname))
                if member.name.startswith("._") or member.suffix.lower() not in {".nsp", ".nsz", ".xci", ".xcz"}:
                    continue
                if found or not entry.isfile or entry.islnk:
                    raise SystemExit(f"{path.stem}: expected one regular game package in this RAR")
                size = entry.size
                if size is None or size <= 0 or size > shutil.disk_usage(path.parent).free:
                    raise SystemExit(f"{path.stem}: RAR member size is invalid or exceeds free space")
                with extracted.open("xb") as dst:
                    for block in entry.get_blocks(1024 * 1024):
                        if dst.tell() + len(block) > size:
                            raise SystemExit(f"{path.stem}: RAR member exceeds declared size")
                        dst.write(block)
                    if dst.tell() != size:
                        raise SystemExit(f"{path.stem}: incomplete RAR member")
                found = True
        if not found:
            raise SystemExit(f"{path.stem}: RAR contains no supported game package")
        extracted.replace(path)
        print(f"Unpacked {path.stem} RAR", flush=True)
    except ArchiveError:
        raise SystemExit(f"{path.stem}: RAR could not be read; verify the archive is complete and password-free") from None
    finally:
        extracted.unlink(missing_ok=True)


def prepare_package(path):
    """Recover the real format after downloading through a URL without a filename."""
    with path.open("rb") as stream:
        header = stream.read(512)
    if header.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        unpack_rar(path)
        with path.open("rb") as stream:
            header = stream.read(512)
    if header.startswith(b"PK\x03\x04"):
        with zipfile.ZipFile(path) as archive:
            packages = [m for m in archive.infolist()
                        if not m.is_dir() and not Path(m.filename).name.startswith("._")
                        and Path(m.filename).suffix.lower() in {".nsp", ".nsz", ".xci", ".xcz"}]
            if len(packages) != 1 or packages[0].flag_bits & 1:
                raise SystemExit(f"{path.stem}: provide one unencrypted game package per input")
            member = packages[0]
            if member.file_size > shutil.disk_usage(path.parent).free:
                raise SystemExit(f"{path.stem}: insufficient space to unpack this input")
            extracted = path.with_suffix(".unpacked")
            with archive.open(member) as src, extracted.open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
        extracted.replace(path)
        with path.open("rb") as stream:
            header = stream.read(512)
    if header.startswith(b"PFS0"):
        count = int.from_bytes(header[4:8], "little")
        strings = int.from_bytes(header[8:12], "little")
        start = 16 + 24 * count
        if not 0 < count <= 65536 or not 0 < strings <= 4 * 1024 * 1024 or start + strings > path.stat().st_size:
            raise SystemExit(f"{path.stem}: invalid or truncated PFS0 header")
        with path.open("rb") as stream:
            stream.seek(16)
            entries = stream.read(count * 24)
            names = stream.read(strings).lower().split(b"\0")
        for offset, size, _, _ in struct.iter_unpack("<QQII", entries):
            if offset + size > path.stat().st_size - start - strings:
                raise SystemExit(f"{path.stem}: game package is truncated")
        suffix = ".nsz" if any(n.endswith(b".ncz") for n in names) else ".nsp"
    elif header[256:260] == b"HEAD":
        suffix = ".xci"
    elif header.lstrip().lower().startswith((b"<html", b"<!doctype")):
        raise SystemExit(f"{path.stem}: download returned a web page; replace the direct download link")
    else:
        raise SystemExit(f"{path.stem}: download is not a recognized NSP, NSZ or XCI package")
    dest = path.with_suffix(suffix)
    path.replace(dest)
    print(f"Verified {path.stem} container: {suffix}, {dest.stat().st_size} bytes", flush=True)
    return dest


def build():
    resources = Path(os.environ["S2ARM_RESOURCES"])
    engine = resources / "Engine"
    jobs = engine / "pack/jobs/main.py"
    python = resources / "Runtime/python/bin/python3"
    library = ROOT / "library"
    common = dict(schema=1, privateRoot=str(ROOT / "private"), library=str(library),
                  resources=str(resources), engineDir=str(engine), engineBundle=str(engine),
                  shellDir=os.environ["BOMBERMAN_SHELL"],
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
    packages = sorted((ROOT / "packages").glob("*.nsp"))
    for path in packages:
        package = prepare_package(path)
        print(f"Importing {path.stem}", flush=True)
        run("import", paths=[str(package)])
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
    for pkg in game["packages"]:
        if pkg["type"] == "update":
            print(f"Verified matching update, package version {int(pkg['version'])}", flush=True)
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
                binary_name = plistlib.loads(ipa.read(info))["CFBundleExecutable"]
                binary = ipa.read(info.rsplit("/", 1)[0] + "/" + binary_name)
                for marker in (b"BombermanActivation", b"openAuthorizedScene:options:", b"super-bomberman-r-2",
                               b"PortThaiHome", b"PortThaiLayoutEditor", b"bmDpadAt:", b"changeOutputHeight:", b"BombermanOutputHeight", preset_bytes(),
                               *(sprite(name) for name in SKINS.values())):
                    if marker not in binary:
                        raise SystemExit("Exported executable is missing the Bomberman gate or arcade controls")
                print("Verified Bomberman activation gate, pre-game menu, layout editor, six reference sprites and embedded layout in the exported IPA")
        dest = ROOT / "stage" / group
        dest.mkdir(parents=True, exist_ok=True)
        os.link(path, dest / path.name)
        print(f"Verified {suffix}: {path.stat().st_size} bytes")
    preset = Path(__file__).with_name("bomberman-a16.json")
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
