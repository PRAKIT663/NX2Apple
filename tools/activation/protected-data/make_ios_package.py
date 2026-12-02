"""Emit a self-contained SwiftPM library for authorized iOS applications."""
import argparse
import shutil
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
SWIFT = (
    "ProtectedDataReader.swift", "ProtectedDataSession.swift",
    "ProtectedDataNativeBridge.swift", "ProtectedDataAccess.swift",
    "ProtectedArchiveCollection.swift", "ProtectedArchiveLaunchGate.swift",
)
HEADERS = ("protected_data_native.h", "protected_file_source.h", "protected_archive_io.h")
PACKAGE = """// swift-tools-version: 5.9
import PackageDescription
let package = Package(
    name: "ProtectedDataKit",
    platforms: [.iOS("18.0"), .macOS(.v13)],
    products: [.library(name: "ProtectedDataKit", type: .static,
                        targets: ["ProtectedDataKit", "ProtectedArchiveIO"])],
    targets: [
        .target(name: "ProtectedArchiveIO", publicHeadersPath: "include"),
        .target(name: "ProtectedDataKit", dependencies: ["ProtectedArchiveIO"])
    ]
)
"""


def create(dest: Path):
    dest.mkdir(parents=True, exist_ok=False)
    swift = dest / "Sources" / "ProtectedDataKit"
    native = dest / "Sources" / "ProtectedArchiveIO"
    headers = native / "include"
    swift.mkdir(parents=True)
    headers.mkdir(parents=True)
    for name in SWIFT:
        shutil.copyfile(SOURCE / name, swift / name)
    for name in HEADERS:
        shutil.copyfile(SOURCE / name, headers / name)
    shutil.copyfile(SOURCE / "protected_archive_io.c", native / "protected_archive_io.c")
    (dest / "Package.swift").write_text(PACKAGE, encoding="utf-8")
    for name in ("ARCHIVE-INTEGRATION.md", "APP-INTEGRATION.md", "integrate_archive_headers.py"):
        shutil.copyfile(SOURCE / name, dest / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    create(parser.parse_args().destination)
