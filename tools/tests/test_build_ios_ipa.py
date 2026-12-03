"""Checks for the IPA packager, using no keys, game code or Apple tools."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from tools import build_ios_ipa as ipa


class Profiles(unittest.TestCase):
    def test_profile_config_preserves_target_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / 'core.xcconfig'
            for profile in ipa.PROFILES:
                with self.subTest(profile=profile):
                    env = ipa.profile_environment(profile, config)
                    self.assertEqual(env['XCODE_XCCONFIG_FILE'], str(config))
                    self.assertEqual(env['NX2APPLE_EXPECT_CORE_FLAGS'], ipa.core_flags(profile))
                    text = config.read_text()
                    self.assertIn(f'DM_IOS_CORE_FLAGS[sdk=iphoneos*] = {ipa.core_flags(profile)}', text)
                    self.assertIn('LLVM_LTO[sdk=iphoneos*] = NO', text)
                    self.assertNotIn('LLVM_LTO[sdk=iphoneos*] = YES', text)
                    self.assertNotIn('OTHER_CFLAGS', text)
                    self.assertNotIn('OTHER_CPLUSPLUSFLAGS', text)
            self.assertIn('-mcpu=apple-a16', ipa.core_flags('A16_Optimized'))
            self.assertIn('-mcpu=apple-a16', ipa.shell_flags('A16_Optimized'))
            self.assertNotIn('-mcpu=', ipa.core_flags('Universal_ARM64'))
            self.assertNotIn('-mcpu=', ipa.shell_flags('Universal_ARM64'))
            self.assertIn('+lse', ipa.core_flags('Universal_ARM64'))

    def test_resolved_core_profile_is_checked(self):
        for profile in ipa.PROFILES:
            with self.subTest(profile=profile):
                flags = f'-DFIXTURE=1 {ipa.core_flags(profile)} -include Gen/framework/objc_namespace.h'
                settings = dict(OTHER_CFLAGS=flags, OTHER_CPLUSPLUSFLAGS=flags,
                                GCC_OPTIMIZATION_LEVEL='3', SWIFT_OPTIMIZATION_LEVEL='-O', LLVM_LTO='NO')
                ipa.validate_resolved_flags(settings, profile)
                with self.assertRaisesRegex(ValueError, 'wrong CPU'):
                    ipa.validate_resolved_flags(dict(settings, OTHER_CFLAGS=flags + ' -mcpu=apple-a18'), profile)
                with self.assertRaisesRegex(ValueError, 'namespace'):
                    ipa.validate_resolved_flags(dict(settings, OTHER_CFLAGS=ipa.core_flags(profile)), profile)
                with self.assertRaisesRegex(ValueError, 'LLVM_LTO'):
                    ipa.validate_resolved_flags(dict(settings, LLVM_LTO='YES'), profile)
                for name in ('OTHER_CFLAGS', 'OTHER_CPLUSPLUSFLAGS', 'OTHER_LDFLAGS'):
                    with self.assertRaisesRegex(ValueError, 'unsafe core LTO'):
                        ipa.validate_resolved_flags(dict(settings, **{name: settings.get(name, '') + ' -flto=thin'}), profile)


class LocalGame(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.title = '0100000000000000'
        self.framework = self.root / f'DmGame{self.title}.framework'
        self.framework.mkdir()
        self.manifest = dict(title_id=self.title, framework=self.framework.name, loader='FH',
                             framework_executable=self.framework.stem, min_os='26.0',
                             name='Example: "Game" & เกม', display_version='2.3.4')
        (self.framework / 'icon.png').write_bytes(b'synthetic icon')
        (self.framework / self.framework.stem).write_bytes(b'synthetic fixture')
        (self.framework / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable': self.framework.stem, 'MinimumOSVersion': '26.0'}))
        (self.framework / 'game.manifest.json').write_text(json.dumps(self.manifest))

    def test_requires_framework_with_its_own_host(self):
        self.assertEqual(ipa.manifest_for(self.framework), self.manifest)
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, loader='FR')))
        with self.assertRaisesRegex(ValueError, 'own host'):
            ipa.manifest_for(self.framework)

    def test_archive_contains_only_the_requested_framework(self):
        real_run = ipa.run

        def commands(*args, env=None, cwd=None, capture=False):
            name = args[0]
            if name == 'bash':
                gen = Path(env['SHELL_DIR']) / 'Gen'
                gen.mkdir(parents=True)
                (gen / 'DmShell.entitlements').touch()
                info = {'MinimumOSVersion': '26.0'}
                for key in ('CFBundleIcons', 'CFBundleIcons~ipad'):
                    info[key] = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['AppIcon60x60']}}
                (gen / 'Info.plist').write_bytes(plistlib.dumps(info))
            elif name == 'xcodebuild':
                # The shell does not contain the problematic HLE assembly.
                self.assertIn('LLVM_LTO=YES', args)
                archive = Path(args[args.index('-archivePath') + 1])
                app = archive / 'Products/Applications/DmShell.app'
                app.mkdir(parents=True)
                (app / 'DmShell').write_bytes(b'synthetic shell')
                info = plistlib.loads((Path(env['SHELL_DIR']) / 'Gen/Info.plist').read_bytes())
                (app / 'Info.plist').write_bytes(plistlib.dumps(info))
                if env.get('DM_SHELL_ICON'):
                    self.assertEqual(env['DM_SHELL_ICON'], str(self.framework / 'icon.png'))
                    self.assertEqual(env['DM_BUNDLE_ID'], 'org.nxnative.game.0100000000000000')
                    self.assertEqual(env['DM_APP_VERSION'], '2.3.4')
                    for icon in ('AppIcon60x60@2x.png', 'AppIcon60x60@3x.png', 'AppIcon76x76@2x.png', 'AppIcon83.5x83.5@2x.png'):
                        (app / icon).write_bytes(b'synthetic icon')
                if env['DM_SHELL_FRAMEWORKS']:
                    shutil.copytree(self.framework, app / 'Frameworks' / self.framework.name)
            elif name == 'ditto':
                shutil.copytree(args[1], args[2])
            elif name != 'plutil':
                return real_run(*args, env=env, cwd=cwd, capture=capture)
            return None

        if not shutil.which('zip') or not shutil.which('unzip'):
            self.skipTest('zip and unzip required')
        with patch.object(ipa, 'run', side_effect=commands):
            for framework, kind in ((None, 'shell-only'), (self.framework, 'local-game'), (self.framework, 'standalone-slim')):
                with self.subTest(kind=kind):
                    out = ipa.archive_shell('A16_Optimized', self.root / kind, framework, standalone=kind == 'standalone-slim')
                    self.assertIn(kind, out.name)
                    with zipfile.ZipFile(out) as archive:
                        names = archive.namelist()
                        self.assertIn('Payload/DmShell.app/DmShell', names)
                        info = plistlib.loads(archive.read('Payload/DmShell.app/Info.plist'))
                        if kind == 'standalone-slim':
                            self.assertEqual(info['CFBundleDisplayName'], self.manifest['name'])
                            self.assertEqual(info['CFBundleShortVersionString'], '2.3.4')
                            self.assertEqual(info['DMStandaloneTitleID'], self.title)
                            self.assertIn('Payload/DmShell.app/AppIcon60x60@3x.png', names)
                        else:
                            self.assertNotIn('DMStandaloneTitleID', info)
                        self.assertEqual(any(n.startswith('Payload/DmShell.app/Frameworks/') for n in names),
                                         framework is not None)
                    self.assertTrue((out.parent / 'Runtime.entitlements').is_file())

    def test_standalone_requires_a_game_icon_and_preserves_display_version(self):
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, display_version='2.0 Beta')))
        metadata, icon = ipa.standalone_metadata(self.framework)
        self.assertEqual(metadata['CFBundleShortVersionString'], '1.0.0')
        self.assertEqual(metadata['DMGameDisplayVersion'], '2.0 Beta')
        icon.unlink()
        with self.assertRaisesRegex(ValueError, 'icon'):
            ipa.standalone_metadata(self.framework)

    def test_metadata_rejects_build_setting_expansion(self):
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, name='$(PRODUCT_NAME)')))
        with self.assertRaisesRegex(ValueError, 'Invalid game name'):
            ipa.standalone_metadata(self.framework)

    def test_real_game_inputs_refused_in_actions(self):
        seed = self.root / 'seed'
        seed.mkdir()
        image = self.root / 'romfs.img'
        image.touch()
        with patch.dict(os.environ, GITHUB_ACTIONS='true'), patch.object(sys, 'argv', [
                'build_ios_ipa.py', 'local-game', '--profile', 'A16_Optimized', '--seed', str(seed),
                '--romfs-image', str(image), '--output', str(self.root / 'new')]), patch.object(ipa, 'require_tools') as tools:
            self.assertEqual(ipa.main(), 1)
            tools.assert_not_called()
            self.assertFalse((self.root / 'new').exists())

    @unittest.skipUnless((ipa.ENGINE / 'dm/tools/romfs_image.py').is_file(), 'sync engine first')
    def test_shader_trailer_is_added_to_an_independent_copy(self):
        romfs_image = ipa.load_romfs_image()

        source = self.root / 'data'
        source.mkdir()
        (source / 'fixture.txt').write_text('Synthetic data')
        image = self.root / 'romfs.img'
        romfs_image.pack(source, image)
        identity = romfs_image.identity(image)
        shader = self.root / 'shaders'
        shader.mkdir()
        (shader / 'gl_shaders.metallib').write_bytes(b'synthetic shader')
        meta = self.root / '.msl-cache'
        meta.mkdir()
        (meta / f'{self.title}.json').write_text(json.dumps(dict(
            lib_path=str(shader), gfx_api='gl', chain='', multi_program=False)))
        manifest = dict(self.manifest, romfs_identity=identity)
        for had_trailer in (False, True):
            with self.subTest(had_trailer=had_trailer):
                if had_trailer:
                    romfs_image.append_msl(image, shader, gfx_api='gl')
                original = image.read_bytes()
                output = self.root / str(had_trailer)
                target = ipa.prepare_device_data(output, self.root, manifest, image)
                self.assertTrue(romfs_image.inspect_msl(target)['has_trailer'])
                self.assertEqual(romfs_image.inspect_msl(target)['gfx_api'], 'gl')
                self.assertTrue(romfs_image.same_identity(romfs_image.identity(target), identity))
                self.assertEqual(image.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, 'does not match'):
            ipa.prepare_device_data(self.root / 'invalid', self.root,
                                    dict(manifest, romfs_identity=''), image)

        # NVN libraries are versioned by shader chain, not only backend.
        nvn = self.root / 'b-test'
        nvn.mkdir()
        (nvn / 'fixture_b.metallib').write_bytes(b'synthetic NVN shader')
        (meta / f'{self.title}.json').write_text(json.dumps(dict(
            lib_path=str(nvn), gfx_api='nvn', chain='b-test', multi_program=False)))
        with self.assertRaisesRegex(ValueError, 'shader chain'):
            ipa.prepare_device_data(self.root / 'wrong-chain', self.root,
                                    dict(manifest, chain='b-other'), image)
        self.assertFalse((self.root / 'wrong-chain').exists())
        target = ipa.prepare_device_data(self.root / 'nvn-output', self.root,
                                        dict(manifest, chain='b-test'), image)
        self.assertEqual(romfs_image.inspect_msl(target)['chain'], 'b-test')


if __name__ == '__main__':
    unittest.main()
