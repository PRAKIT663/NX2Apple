"""Regression checks for the original controller asset pack and generated header."""
import base64
import re
import struct
import tempfile
import unittest
from pathlib import Path

from apply_gold_touch_skin import NAMES, generate


class GoldSkinTests(unittest.TestCase):
    def test_all_assets_are_valid_and_embed_exactly(self):
        source = Path(__file__).with_name("gold-touch-skin")
        self.assertEqual({p.stem for p in source.glob("*.png")}, set(NAMES))
        with tempfile.TemporaryDirectory() as folder:
            header = Path(folder) / "GoldTouchSkin.h"
            generate(source, header)
            text = header.read_text()
            for name in NAMES:
                match = re.search(r'@"' + name + r'":\n((?:\s+@"[A-Za-z0-9+/=]+"\n?)+),', text)
                self.assertIsNotNone(match, name)
                data = base64.b64decode("".join(re.findall(r'@"([A-Za-z0-9+/=]+)"', match.group(1))), validate=True)
                self.assertEqual(data, (source / f"{name}.png").read_bytes())
                self.assertEqual(struct.unpack(">IIBB", data[16:26]), (160, 160, 8, 6))

    def test_missing_asset_fails_build(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                generate(Path(folder), Path(folder) / "GoldTouchSkin.h")


if __name__ == "__main__":
    unittest.main()
