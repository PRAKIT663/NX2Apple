#!/usr/bin/env python3
"""Create a release for authorized files, with a separate private server-key map."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil

from protect_data import Package, atomic_write, pack

SLUG = re.compile(r"[a-z0-9-]{1,64}\Z")
PACKAGE_ID = re.compile(r"[a-f0-9]{32}\Z")
KEY = re.compile(r"[a-f0-9]{64}\Z")

def load_keys(path):
    if path is None:
        return {}
    with open(path, encoding="utf-8") as f:
        mapping = json.load(f)
    if not isinstance(mapping, dict):
        raise ValueError("invalid previous key map")
    for game, packages in mapping.items():
        if not SLUG.fullmatch(game) or not isinstance(packages, dict):
            raise ValueError("invalid previous game map")
        for package, key in packages.items():
            if not PACKAGE_ID.fullmatch(package) or not isinstance(key, str) or not KEY.fullmatch(key):
                raise ValueError("invalid previous package map")
    return mapping

def verify_package(output, key):
    digest = hashlib.sha256()
    with Package(output, key) as package:
        for i in range(package.chunks):
            package.read_chunk(i)
        package.file.seek(0)
        for block in iter(lambda: package.file.read(1024 * 1024), b""):
            digest.update(block)
        return package.size, package.id.hex(), digest.hexdigest()

def prepare(game, sources, public_dir, private_dir, previous_keys=None):
    if not SLUG.fullmatch(game):
        raise ValueError("invalid game identifier")
    public_dir, private_dir = Path(public_dir).resolve(), Path(private_dir).resolve()
    if public_dir == private_dir or public_dir in private_dir.parents or private_dir in public_dir.parents:
        raise ValueError("public and private directories must be separate")
    if public_dir.exists() or private_dir.exists():
        raise FileExistsError("release output directories must be new")
    sources = [Path(s).resolve(strict=True) for s in sources]
    names = [s.name + ".nxdata" for s in sources]
    if not sources or len(names) != len(set(names)) or not all(s.is_file() for s in sources):
        raise ValueError("provide regular files with distinct names")
    keys = load_keys(previous_keys)
    packages = keys.setdefault(game, {})
    manifest = {"format": "NXDATA1", "game": game, "files": []}
    # Reserve both directories without replacing any existing data.
    public_dir.mkdir(mode=0o700)
    try:
        private_dir.mkdir(mode=0o700)
    except BaseException:
        public_dir.rmdir()
        raise
    try:
        for source, name in zip(sources, names):
            key = secrets.token_bytes(32)
            package_id = pack(source, public_dir / name, key)
            size, verified_id, sha = verify_package(public_dir / name, key)
            if verified_id != package_id or any(package_id in group for group in keys.values()):
                raise ValueError("package ID collision or mismatch")
            packages[package_id] = key.hex()
            manifest["files"].append({"originalName": source.name, "file": name,
                                      "packageId": package_id, "plaintextBytes": size,
                                      "sha256": sha})
        secret = json.dumps(keys, separators=(",", ":")).encode()
        # Cloudflare Worker secret values are limited to 5 KiB.
        if len(secret) > 5120:
            raise ValueError("key map exceeds Cloudflare secret size; retire old keys explicitly")
        atomic_write(private_dir / "PROTECTED_DATA_KEYS.json", lambda f: f.write(secret))
        atomic_write(public_dir / "manifest.json", lambda f: f.write(
            (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()))
    except BaseException:
        shutil.rmtree(public_dir)
        shutil.rmtree(private_dir)
        raise
    return manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True)
    parser.add_argument("--public-dir", required=True)
    parser.add_argument("--private-dir", required=True)
    parser.add_argument("--previous-keys")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    result = prepare(args.game, args.files, args.public_dir, args.private_dir, args.previous_keys)
    print(f"Verified {len(result['files'])} encrypted package(s).")
    print("Upload ONLY the public directory. Keep the private key map in server secrets.")

if __name__ == "__main__":
    main()
