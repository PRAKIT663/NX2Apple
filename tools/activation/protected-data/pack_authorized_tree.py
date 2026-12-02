#!/usr/bin/env python3
"""Encrypt an authorized input directory for an existing app; never emit root or package keys."""
import argparse
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil

from prepare_release import SLUG, KEY, verify_package
from protect_data import atomic_write, pack

def derive_key(root, app, package):
    if not SLUG.fullmatch(app) or len(root) != 32 or len(package) != 16:
        raise ValueError("invalid key derivation parameters")
    return hmac.digest(root, b"NXDATA1-KDF\0" + app.encode("ascii") + b"\0" + package, "sha256")

def root_for(app, config):
    if not SLUG.fullmatch(app):
        raise ValueError("invalid application identifier")
    try:
        mapping = json.loads(config)
        value = mapping[app]
    except (ValueError, TypeError, KeyError):
        raise ValueError("missing application root in server secret") from None
    if not isinstance(value, str) or not KEY.fullmatch(value):
        raise ValueError("invalid application root")
    return bytes.fromhex(value)

def protect_tree(app, source, output, root):
    source, output = Path(source).resolve(strict=True), Path(output).resolve()
    if not source.is_dir() or output == source or source in output.parents or output in source.parents:
        raise ValueError("input and output must be separate directories")
    if output.exists():
        raise FileExistsError("output directory must be new")
    files = []
    for path in source.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("input must contain only regular files and directories")
        if path.is_file():
            files.append(path)
    if not files:
        raise ValueError("input directory is empty")
    # Avoid failing halfway through a large release on a small runner.
    needed = sum(path.stat().st_size + 44 + max(1, (path.stat().st_size + 1048575) // 1048576)*16
                 for path in files)
    if shutil.disk_usage(output.parent).free < needed + 16 * 1024 * 1024:
        raise ValueError("not enough free space for encrypted output; use a runner with more storage")
    output.mkdir(mode=0o700)
    manifest = {"format": "NXDATA1", "app": app, "files": []}
    try:
        for path in sorted(files):
            rel = path.relative_to(source).as_posix()
            # Put all encrypted files below a dedicated prefix, avoiding
            # collision with the public manifest and preserving nested paths.
            name = "data/" + rel + ".nxdata"
            dest = output / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            package = secrets.token_bytes(16)
            key = derive_key(root, app, package)
            package_id = pack(path, dest, key, package_id=package)
            size, verified_id, sha = verify_package(dest, key)
            if verified_id != package_id:
                raise ValueError("package authentication failed")
            manifest["files"].append({"originalName": rel, "file": name,
                                      "packageId": package_id, "plaintextBytes": size,
                                      "sha256": sha})
        atomic_write(output / "manifest.json", lambda f: f.write(
            (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()))
    except BaseException:
        shutil.rmtree(output)
        raise
    return manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        root = root_for(args.app, os.environ.get("PROTECTED_DATA_ROOTS", ""))
        manifest = protect_tree(args.app, args.input, args.output, root)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Protected release failed: {error}\n")
    print(f"Verified {len(manifest['files'])} encrypted file(s). No key material was exported.")

if __name__ == "__main__":
    main()
