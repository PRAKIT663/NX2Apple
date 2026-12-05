"""Exercise the launcher's settings generator without a game dump or GPU."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GENERATOR = Path(__file__).resolve().parents[2] / 'engine/dm/games/settings.py'
FISHING = '0100ABF02A89C000'
OTHER = '0100000000000000'


class FishingGraphicsTests(unittest.TestCase):
    def settings(self, folder, title, platform, backend):
        # Pass the fixture by path so it cannot shadow a registered build profile.
        profile = folder / title
        profile.mkdir(exist_ok=True)
        (profile / 'game.tsv').write_text(
            f'name\tFixture\ntitle_id\t{title}\nprogram_id\t{title}\nmodules\tmain\n'
            'romfs_marker\tfixture\nmem_reserve\t0\nmem_alias\t0\nmem_stack\t0\napp_pool\t0\n'
        )
        output = folder / 'settings.json'
        subprocess.run([sys.executable, str(GENERATOR), str(profile), str(folder),
                        str(folder / 'missing.nacp'), str(output)],
                       env=dict(os.environ, SETTINGS_PLATFORM=platform, GFXAPI=backend),
                       check=True, stdout=subprocess.DEVNULL)
        return {row['env']: row for row in json.loads(output.read_text())['settings']}

    def test_recommended_texture_default_is_scoped_to_fishing_on_ios_nvn(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for title, platform, backend, expected in (
                (FISHING, 'ios', 'nvn', '1'), (OTHER, 'ios', 'nvn', '0'),
                (FISHING, 'mac', 'nvn', '0'), (FISHING, 'ios', 'vulkan', None),
                (FISHING, 'ios', 'gl', None),
            ):
                with self.subTest(title=title, platform=platform, backend=backend):
                    settings = self.settings(folder, title, platform, backend)
                    texture = settings.get('DM_NVN_TEX_MIP_SKIP')
                    if expected is None:
                        self.assertIsNone(texture)
                    else:
                        self.assertEqual(texture['default'], expected)
                        self.assertEqual([v for v, _ in texture['options']], ['0', '1', '2'])
                    self.assertNotIn('DM_DYNAMIC_RESOLUTION', settings)
                    self.assertNotIn('DM_FPS_TARGET', settings)
