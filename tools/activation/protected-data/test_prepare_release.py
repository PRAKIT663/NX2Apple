import json
from pathlib import Path
import tempfile
import unittest

from prepare_release import prepare
from protect_data import Package

class ReleaseTests(unittest.TestCase):
    def test_release_separates_keys_and_preserves_existing_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "own-data.bin"
            original = b"original authorized synthetic data\n" * 70000
            source.write_bytes(original)
            old = root / "old.json"
            previous = {"other": {"a"*32: "b"*64}}
            old.write_text(json.dumps(previous))
            public = root / "public"
            private = root / "private"
            result = prepare("my-app", [source], public, private, old)
            pkg = result["files"][0]
            keys = json.loads((private / "PROTECTED_DATA_KEYS.json").read_text())
            self.assertEqual(keys["other"], previous["other"])
            self.assertEqual(set(p.name for p in public.iterdir()), {"own-data.bin.nxdata", "manifest.json"})
            key = keys["my-app"][pkg["packageId"]]
            self.assertNotIn(key, (public / "manifest.json").read_text())
            self.assertNotIn(original[:200], (public / pkg["file"]).read_bytes())
            with Package(public / pkg["file"], bytes.fromhex(key)) as reader:
                self.assertEqual(reader.read_range(0, len(original)), original)
            self.assertEqual((private / "PROTECTED_DATA_KEYS.json").stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                prepare("my-app", [source], public, private)
            self.assertEqual(source.read_bytes(), original)

    def test_reject_private_inside_public(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                prepare("app", [source], root / "publish", root / "publish" / "private")
            self.assertFalse((root / "publish").exists())

    def test_invalid_previous_key_config_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "input"
            src.write_bytes(b"fixture")
            old = root / "old.json"
            old.write_text('{"app":{"wrong":"key"}}')
            with self.assertRaises(ValueError):
                prepare("app", [src], root / "public", root / "private", old)
            self.assertFalse((root / "public").exists())

if __name__ == "__main__":
    unittest.main()
