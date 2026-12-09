"""Check the original runtime kit against the pinned iOS engine, without game data."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'tools/ios-performance-kit'
ENGINE = ROOT / 'engine'
SPEC = importlib.util.spec_from_file_location('nx2apple_runtime_kit', KIT / 'install.py')
kit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kit)
TARGETS = ('dm/ios/Sources/front_ios.m', 'dm/ios/Sources/DmGamepad.m',
           'dm/ios/Sources/GameMenu.swift', 'dm/games/settings.tsv')


class OriginalPolicies(unittest.TestCase):
    def test_exact_original_artwork_is_embedded(self):
        header = kit.artwork_header()
        entries = re.findall(r'\{"([a-z]+)", "([A-Z_]+)",\n(.*?)\n    \},', header, re.S)
        self.assertEqual(len(entries), 180)
        self.assertEqual(len(kit.ARTWORK), 9)
        for theme, slot, body in entries:
            data = base64.b64decode(''.join(re.findall(r'"([A-Za-z0-9+/=]+)"', body)))
            self.assertEqual(data, (kit.ARTWORK[theme] / (slot + '.png')).read_bytes())
        self.assertEqual(header, kit.artwork_header())

    @unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
    def test_original_c_policies(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('presentation', 'camera_policy', 'texture_policy'):
                with self.subTest(policy=name):
                    output = Path(tmp) / name
                    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                    '-I', str(KIT / 'src'), str(KIT / 'tests' / f'test_{name}.c'),
                                    '-lm', '-o', str(output)], check=True)
                    subprocess.run([str(output)], check=True)


@unittest.skipUnless(all((ENGINE / path).is_file() for path in TARGETS), 'sync the engine first')
class SyncedEngine(unittest.TestCase):
    def test_install_on_synced_sources_preserves_native_input_and_layout(self):
        prepared = kit.prepare(ENGINE, 'balanced', 'ember')
        src = ENGINE / 'dm/ios/Sources'
        original = (src / 'DmGamepad.m').read_text()
        pad = prepared[src / 'DmGamepad.m']
        # The old framework had its own publisher. The adapted artwork must
        # keep the current single publisher, modern geometry and teardown.
        publish = 'dm_input_set(g_touch_btn | g_shake_btn, g_touch_lx, g_touch_ly, g_touch_rx, g_touch_ry);'
        self.assertEqual(pad.count(publish), original.count(publish))
        self.assertEqual(pad.split('// ---- Physical controllers ----', 1)[1],
                         original.split('// ---- Physical controllers ----', 1)[1])
        for marker in ('dm_pad_hit(self.geo', 'dm_pad_layout_parse(arrangement', 'DM_TOUCH_SIZE',
                       'DM_TOUCH_STICK', 'DM_TOUCH_LAYOUT', 'dm_touch_set(t, n)', 'dm_runtime_camera_apply(&ax[2], &ax[3])'):
            self.assertIn(marker, pad)
        self.assertNotIn(src / 'DmPadGeometry.h', prepared)
        front = prepared[src / 'front_ios.m']
        self.assertIn('dm_plan_presentation(self.bounds.size.width', front)
        self.assertIn('l.drawableSize = px; dm_fstep_settle();', front)
        self.assertIn('dm_gamepad_runtime_style_changed()', front)
        self.assertIn('dispatch_get_main_queue(), ^{ [g_root.game setNeedsLayout]; }', front)
        menu = prepared[src / 'GameMenu.swift']
        self.assertIn('RuntimeControlSkinPicker.shared.makeMenu()', menu)
        self.assertIn('shellMenuRow(shell, $0, fixed: fixed)', menu)
        self.assertIn('DM_ENV_FILE_KEYS', menu)
        self.assertIn('DM_OUTPUT_SCALE', menu)
        self.assertIn('DM_TOUCH_THEME', menu)
        self.assertIn('RuntimeControlSkinChanged', menu)
        self.assertIn('dm_quit_menu()', menu)
        self.assertNotIn('OfflineLicense', menu)
        self.assertNotIn('setAuthorized(', menu)
        self.assertIn('#define DM_RUNTIME_DEFAULT_OUTPUT_SCALE "720"', prepared[src / 'runtime_kit_defaults.h'])

    def test_installer_fails_closed_on_drift_and_is_not_double_applied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in TARGETS:
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ENGINE / name, dest)
            pad = root / TARGETS[1]
            original = pad.read_text()
            pad.write_text(original.replace('static BOOL fullOnly(int b)', 'static BOOL changedByUpstream(int b)'))
            snapshots = {name: (root / name).read_bytes() for name in TARGETS}
            with self.assertRaisesRegex(ValueError, 'anchor'):
                kit.install(root, 'automatic', 'ember')
            self.assertEqual(snapshots, {name: (root / name).read_bytes() for name in TARGETS})
            self.assertFalse((pad.parent / 'EmberTouchSkinAssets.h').exists())
            pad.write_text(original)
            kit.install(root, 'battery', 'bronze')
            self.assertIn('@"bronze"', (pad.parent / 'runtime_kit_defaults.h').read_text())
            self.assertTrue((pad.parent / 'EmberTouchSkinAssets.h').is_file())
            with self.assertRaisesRegex(ValueError, 'already applied'):
                kit.install(root, 'battery', 'bronze')

    def test_runtime_defaults_preserve_engine_capability_gates(self):
        table = (ENGINE / 'dm/games/settings.tsv').read_text()
        originals = {r.split('\t')[0]: r.split('\t') for r in table.splitlines()
                     if r.startswith(('DM_FPS_TARGET\t', 'DM_PRESENT_INTERVAL\t'))}
        for name, (height, fps) in kit.PERFORMANCE.items():
            with self.subTest(profile=name):
                modified = kit.settings_table(table, name, 'ember')
                parsed = {r.split('\t')[0]: r.split('\t') for r in modified.splitlines() if r.startswith('DM_')}
                self.assertEqual(parsed['DM_OUTPUT_SCALE'][3], height)
                self.assertEqual(parsed['DM_TOUCH_THEME'][3], 'ember')
                for key, before in originals.items():
                    after = parsed[key]
                    self.assertEqual(after[:3] + after[4:], before[:3] + before[4:])
                    if fps is None:
                        self.assertEqual(after[3], before[3])
                    elif key == 'DM_FPS_TARGET':
                        self.assertEqual(after[3], fps + '|' + before[3])
                    else:
                        self.assertEqual(after[3], ('display' if fps == '60' else 'game') + '|' + before[3])
                for key in ('DM_RENDER_SCALE', 'DM_TOUCH_SIZE', 'DM_TOUCH_STICK', 'DM_OPMODE',
                            'DM_PSO_MTL4', 'DM_NVN_TEX_MIP_SKIP', 'DM_PRESENT_UPSCALE'):
                    before = next(r for r in table.splitlines() if r.startswith(key + '\t')).split('\t')
                    after = parsed[key]
                    if name == 're4-a16' and key in kit.RE4_A16_DEFAULTS:
                        self.assertEqual(after[:3] + after[4:], before[:3] + before[4:])
                        self.assertEqual(after[3], kit.RE4_A16_DEFAULTS[key] + '|' + before[3].split('|')[-1])
                    else:
                        self.assertEqual(after, before)

    def test_re4_preserves_all_gates_and_platform_defaults(self):
        source = (ENGINE / 'dm/games/settings.tsv').read_text()
        updated = kit.settings_table(source, 're4-a16', 'ember').splitlines()
        for original, new in zip(source.splitlines(), updated):
            fields = original.split('\t')
            if fields[0] in kit.RE4_A16_DEFAULTS:
                fields[3] = kit.RE4_A16_DEFAULTS[fields[0]] + '|' + fields[3].split('|')[-1]
            self.assertEqual(fields, new.split('\t'))
        self.assertIn('needs=DM_PSO_MTL4=1', next(r for r in updated if r.startswith('DM_PSO_PREBUILD\t')))
        self.assertTrue(any(r.startswith('DM_OPMODE\t') and r.split('\t')[3].startswith('0|') for r in updated))

    def test_real_settings_generator_emits_only_supported_rows(self):
        table = (ENGINE / 'dm/games/settings.tsv').read_text()
        updated = kit.settings_table(table, 'battery', 'arctic')
        # Run the real settings generator with the proposed table and synthetic
        # paths: no title data, graphics compilation, or game keys are involved.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'settings.tsv'
            path.write_text(updated)
            script = '''
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import settings
def rows():
    for n, line in enumerate(Path(sys.argv[2]).read_text().splitlines(), 1):
        if line.strip() and not line.startswith('#'):
            fields = line.split('\\t')
            yield n, fields + [''] * (9-len(fields))
settings.rows = rows
print(json.dumps([
    settings.build('0100000011D90000', sys.argv[3], sys.argv[3]+'/missing.nacp'),
    settings.build('0100000000010000', sys.argv[3], sys.argv[3]+'/missing.nacp')
]))
'''
            env = dict(os.environ, SETTINGS_PLATFORM='ios', GFXAPI='nvn')
            result = subprocess.run([sys.executable, '-c', script, str(ENGINE / 'dm/games'), str(path), tmp],
                                    env=env, capture_output=True, text=True, check=True)
            supported, unsupported = [{r['env']: r for r in game['settings']} for game in json.loads(result.stdout)]
            self.assertEqual(supported['DM_FPS_TARGET']['default'], '30')
            self.assertNotIn('DM_FPS_TARGET', unsupported)
            for game in (supported, unsupported):
                self.assertEqual(game['DM_OUTPUT_SCALE']['default'], '540')
                self.assertEqual(game['DM_TOUCH_THEME']['default'], 'arctic')
                self.assertEqual(game['DM_CAMERA_AREA']['default'], '1')


if __name__ == '__main__':
    unittest.main()
