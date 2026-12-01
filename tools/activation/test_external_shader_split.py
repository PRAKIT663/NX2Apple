"""Exercise the split with synthetic, non-game data and the pinned image writer."""
from pathlib import Path
import plistlib
import sys
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

from stage_dragon_ball_romfs import load_romfs, stage, validate_slim_size, SLIM_COMPRESSED_MAX, SLIM_UNPACKED_MAX

ENGINE = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else None


@unittest.skipIf(ENGINE is None, "Pass the pinned engine checkout")
class SplitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.romfs = load_romfs(ENGINE)
        self.build = self.root / 'build'
        self.build.mkdir()
        self.rom = self.make_image('rom', self.build / 'RomFS.img')
        self.shader = self.make_image('shader', self.root / 'shader.img')
        self.source = self.root / 'source.ipa'
        self.output = self.root / 'slim.ipa'
        self.data = self.root / 'data'
        self.prefix = 'Payload/Synthetic.app/'

    def make_image(self, label, destination):
        folder = self.root / label
        folder.mkdir()
        (folder / f'{label}.bin').write_bytes((label * 1024).encode())
        self.romfs.pack(folder, destination)
        return destination

    def fixture(self, *, shader_path='msl/b-test123.img', identity=None, shader_bytes=None):
        with ZipFile(self.source, 'w') as z:
            z.writestr(self.prefix + 'Info.plist', plistlib.dumps({'CFBundleExecutable': 'Synthetic', 'DMChain': 'test123'}))
            z.writestr(self.prefix + 'Synthetic', b'example executable')
            z.writestr(self.prefix + 'Assets.car', b'example artwork')
            z.writestr(self.prefix + 'romfs.id', identity or self.romfs.identity(self.rom))
            z.writestr(self.prefix + shader_path, self.shader.read_bytes() if shader_bytes is None else shader_bytes)

    def test_signing_archive_size_limits(self):
        e = ZipInfo("Payload/Synthetic.app/Synthetic")
        e.file_size = SLIM_UNPACKED_MAX
        self.assertEqual(validate_slim_size([e], SLIM_COMPRESSED_MAX), SLIM_UNPACKED_MAX)
        with self.assertRaises(ValueError):
            validate_slim_size([e], SLIM_COMPRESSED_MAX + 1)
        e.file_size += 1
        with self.assertRaises(ValueError):
            validate_slim_size([e], 1)

    def test_matching_external_assets(self):
        self.fixture()
        stage(ENGINE, self.source, self.build, self.output, self.data)
        self.assertEqual((self.data / 'romfs.img').read_bytes(), self.rom.read_bytes())
        self.assertEqual((self.data / 'msl/b-test123.img').read_bytes(), self.shader.read_bytes())
        with ZipFile(self.output) as z:
            self.assertIsNone(z.testzip())
            self.assertFalse(any('/msl/' in n for n in z.namelist()))
            self.assertEqual(z.read(self.prefix + 'Synthetic'), b'example executable')
            self.assertEqual(z.read(self.prefix + 'Assets.car'), b'example artwork')
            self.assertTrue(self.romfs.same_identity(z.read(self.prefix + 'ExternalShaders').decode(), self.romfs.identity(self.shader)))

    def test_wrong_shader_chain_refused(self):
        self.fixture(shader_path='msl/b-unrelated.img')
        with self.assertRaises(ValueError):
            stage(ENGINE, self.source, self.build, self.output, self.data)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.data.exists())

    def test_truncated_shader_refused(self):
        self.fixture(shader_bytes=self.shader.read_bytes()[:-1])
        with self.assertRaises(ValueError):
            stage(ENGINE, self.source, self.build, self.output, self.data)
        self.assertFalse(self.output.exists())

    def test_wrong_rom_refused(self):
        self.fixture(identity=self.romfs.identity(self.shader))
        with self.assertRaises(ValueError):
            stage(ENGINE, self.source, self.build, self.output, self.data)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
