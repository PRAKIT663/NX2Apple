"""Checks for the IPA packager, using no keys, game code or Apple tools."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

from tools import build_ios_ipa as ipa
from tools import build_private_game_ipa as private

HAS_AES_ZIP = importlib.util.find_spec('pyzipper') is not None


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
                    for flag in ('-flto', '-flto=thin', '-flto=full'):
                        with self.subTest(name=name, flag=flag):
                            with self.assertRaisesRegex(ValueError, 'unsafe core LTO'):
                                ipa.validate_resolved_flags(
                                    dict(settings, **{name: settings.get(name, '') + ' ' + flag}), profile)


class LocalGame(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.title = '0100000000000000'
        self.framework = self.root / f'DmGame{self.title}.framework'
        self.framework.mkdir()
        self.manifest = dict(title_id=self.title, framework=self.framework.name, loader='FH',
                             framework_executable=self.framework.stem, min_os='26.0')
        (self.framework / self.framework.stem).write_bytes(b'synthetic fixture')
        (self.framework / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable': self.framework.stem, 'MinimumOSVersion': '26.0'}))
        (self.framework / 'game.manifest.json').write_text(json.dumps(self.manifest))

    def test_requires_framework_with_its_own_host(self):
        self.assertEqual(ipa.manifest_for(self.framework), self.manifest)
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, loader='FR')))
        with self.assertRaisesRegex(ValueError, 'own host'):
            ipa.manifest_for(self.framework)

    def test_standalone_identity_uses_the_exact_title_and_icon_not_the_profile(self):
        fixture_name = 'Fixture: 日本語 & "ไทย"'
        icon = self.framework / 'icon.png'
        icon.write_bytes(b'synthetic icon')
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, name=fixture_name)))
        metadata, source = ipa.standalone_identity(self.framework)
        self.assertEqual(source, icon)
        self.assertEqual(metadata, {
            'CFBundleDisplayName': fixture_name,
            'CFBundleName': fixture_name,
            'CFBundleIdentifier': 'com.nx2apple.game.' + self.title.lower(),
            'DMStandaloneTitleID': self.title,
        })
        # A different title can coexist with the first app.
        other = '0100000000000001'
        other_fw = self.root / f'DmGame{other}.framework'
        shutil.copytree(self.framework, other_fw)
        (other_fw / self.framework.stem).rename(other_fw / other_fw.stem)
        (other_fw / 'Info.plist').write_bytes(plistlib.dumps({
            'CFBundleExecutable': other_fw.stem, 'MinimumOSVersion': '26.0'}))
        (other_fw / 'game.manifest.json').write_text(json.dumps(dict(
            self.manifest, name=fixture_name, title_id=other, framework=other_fw.name,
            framework_executable=other_fw.stem)))
        self.assertNotEqual(ipa.standalone_identity(other_fw)[0]['CFBundleIdentifier'],
                            metadata['CFBundleIdentifier'])
        icon.rename(self.framework / 'icon.jpg')
        self.assertEqual(ipa.standalone_identity(self.framework)[1].name, 'icon.jpg')

    def test_standalone_never_falls_back_to_nx_branding(self):
        for name in ('', '  ', 'game\nother', '$(PRODUCT_NAME)', '${DM_SHELL_NAME}', None):
            with self.subTest(name=name):
                (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, name=name)))
                with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'invalid game name'):
                    ipa.standalone_identity(self.framework)
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, name='Valid Fixture')))
        with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'No game icon'):
            ipa.standalone_identity(self.framework)

    def test_archive_rejects_missing_or_replaced_game_icons_and_identity(self):
        from PIL import Image, PngImagePlugin

        gen = self.root / 'Gen'
        icons = gen / 'LegacyIcons'
        icons.mkdir(parents=True)
        app = self.root / 'app'
        app.mkdir()
        metadata = {'CFBundleDisplayName': 'Fixture', 'CFBundleIdentifier': 'com.nx2apple.game.' + self.title}
        primary = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['AppIcon60x60']}}
        info = dict(metadata, CFBundleIcons=primary, **{'CFBundleIcons~ipad': primary})
        (gen / 'Info.plist').write_bytes(plistlib.dumps(info))
        resource = 'AppIcon60x60@3x.png'
        artwork = Image.new('RGB', (180, 180), (30, 180, 90))
        text = PngImagePlugin.PngInfo()
        text.add_text('fixture', 'transient PNG metadata')
        artwork.save(icons / resource, pnginfo=text, compress_level=1)
        # Model Xcode's copypng stripping text and re-encoding the same image.
        artwork.save(app / resource, compress_level=9)
        self.assertNotEqual((icons / resource).read_bytes(), (app / resource).read_bytes())
        ipa.check_standalone_archive(app, info, metadata, gen)
        with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'game identity'):
            ipa.check_standalone_archive(app, dict(info, CFBundleDisplayName='NX2Apple'), metadata, gen)
        with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'declare the game icons'):
            ipa.check_standalone_archive(app, dict(info, CFBundleIcons={}), metadata, gen)
        for image in (Image.new('RGB', (180, 180), (180, 30, 90)),
                      Image.new('RGB', (120, 120), (30, 180, 90)),
                      Image.new('RGBA', (180, 180), (30, 180, 90, 0))):
            image.save(app / resource)
            with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'icon resources'):
                ipa.check_standalone_archive(app, info, metadata, gen)
        (app / resource).write_bytes(b'not a PNG')
        with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'icon resources'):
            ipa.check_standalone_archive(app, info, metadata, gen)
        (app / resource).unlink()
        with self.assertRaisesRegex(ipa.StandaloneIdentityError, 'icon resources'):
            ipa.check_standalone_archive(app, info, metadata, gen)

    def test_archive_contains_only_the_requested_framework(self):
        from PIL import Image
        real_run = ipa.run

        def commands(*args, env=None, cwd=None, capture=False, log=None):
            name = args[0]
            if log is not None:
                log.write('synthetic archive stage\n')
            if name == 'bash':
                gen = Path(env['SHELL_DIR']) / 'Gen'
                gen.mkdir(parents=True)
                (gen / 'DmShell.entitlements').touch()
                if env.get('DM_SHELL_ICON'):
                    self.assertEqual(Path(env['DM_SHELL_ICON']), self.framework / 'icon.png')
                    self.assertEqual(env['DM_BUNDLE_ID'], 'com.nx2apple.game.' + self.title)
                    self.assertEqual(env['DM_SHELL_NAME'], 'NX2Apple')
                    primary = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['AppIcon60x60']}}
                    info = {'CFBundleIcons': primary, 'CFBundleIcons~ipad': primary}
                    (gen / 'Info.plist').write_bytes(plistlib.dumps(info))
                    (gen / 'LegacyIcons').mkdir()
                    Image.new('RGB', (180, 180), (30, 180, 90)).save(gen / 'LegacyIcons/AppIcon60x60@3x.png')
            elif name == 'xcodebuild':
                # Keep LTO for the independent shell, not the game framework.
                self.assertIn('LLVM_LTO=YES', args)
                self.assertNotIn('XCODE_XCCONFIG_FILE', env)
                archive = Path(args[args.index('-archivePath') + 1])
                app = archive / 'Products/Applications/DmShell.app'
                app.mkdir(parents=True)
                (app / 'DmShell').write_bytes(b'synthetic shell')
                info = {'MinimumOSVersion': '26.0'}
                if env.get('DM_SHELL_ICON'):
                    gen = Path(env['SHELL_DIR']) / 'Gen'
                    info.update(plistlib.loads((gen / 'Info.plist').read_bytes()))
                    self.assertEqual(info['CFBundleDisplayName'], 'Fixture & Game')
                    self.assertEqual(info['DMStandaloneTitleID'], self.title)
                    for icon in (gen / 'LegacyIcons').iterdir():
                        # Simulate Xcode emitting a device PNG encoding that
                        # Pillow cannot read. Only the unsigned staged payload
                        # should be repaired from the known generated source.
                        (app / icon.name).write_bytes(b'fixture device-encoded PNG')
                (app / 'Info.plist').write_bytes(plistlib.dumps(info))
                if env['DM_SHELL_FRAMEWORKS']:
                    shutil.copytree(self.framework, app / 'Frameworks' / self.framework.name)
            elif name == 'ditto':
                shutil.copytree(args[1], args[2])
            elif name != 'plutil':
                return real_run(*args, env=env, cwd=cwd, capture=capture, log=log)
            return None

        if not shutil.which('zip') or not shutil.which('unzip'):
            self.skipTest('zip and unzip required')
        (self.framework / 'game.manifest.json').write_text(json.dumps(dict(self.manifest, name='Fixture & Game')))
        (self.framework / 'icon.png').write_bytes(b'synthetic game icon')
        with patch.object(ipa, 'run', side_effect=commands):
            for framework, kind in ((None, 'shell-only'), (self.framework, 'local-game'),
                                    (self.framework, 'standalone-slim')):
                with self.subTest(kind=kind):
                    log_path = self.root / f'{kind}.log'
                    with log_path.open('w') as log:
                        out = ipa.archive_shell('A16_Optimized', self.root / kind, framework,
                                                standalone=kind == 'standalone-slim', log=log if framework else None)
                    self.assertEqual('synthetic archive stage' in log_path.read_text(), framework is not None)
                    self.assertIn(kind, out.name)
                    with zipfile.ZipFile(out) as archive:
                        names = archive.namelist()
                        self.assertIn('Payload/DmShell.app/DmShell', names)
                        self.assertEqual(any(n.startswith('Payload/DmShell.app/Frameworks/') for n in names),
                                         framework is not None)
                        info = plistlib.loads(archive.read('Payload/DmShell.app/Info.plist'))
                        if kind == 'standalone-slim':
                            self.assertEqual(info['CFBundleDisplayName'], 'Fixture & Game')
                            self.assertEqual(info['CFBundleIdentifier'], 'com.nx2apple.game.' + self.title)
                            with Image.open(io.BytesIO(archive.read('Payload/DmShell.app/AppIcon60x60@3x.png'))) as icon:
                                self.assertEqual((icon.size, icon.getpixel((90, 90))), ((180, 180), (30, 180, 90)))
                        else:
                            self.assertNotIn('DMStandaloneTitleID', info)
                    signing = plistlib.loads((out.parent / 'Runtime.entitlements').read_bytes())
                    self.assertIs(signing['com.apple.developer.kernel.increased-memory-limit'], True)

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
        # The private CI path consumes its temporary extraction instead of
        # duplicating a large image. The published image keeps the identity.
        target = ipa.prepare_device_data(self.root / 'consume', self.root, manifest, image,
                                         consume_image=True)
        self.assertFalse(image.exists())
        self.assertTrue(romfs_image.inspect_msl(target)['has_trailer'])
        self.assertTrue(romfs_image.same_identity(romfs_image.identity(target), identity))


class PrivateGame(unittest.TestCase):
    """Exercise downloads, gating and staging with synthetic files, no game or key material."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.password = b'synthetic-test-password-not-a-real-secret'
        self.urls = dict(GAME_URL='https://example.invalid/download?token=fixture',
                         KEYS_URL='https://example.invalid/keys?token=fixture',
                         UPDATE_URL='https://example.invalid/update.nsz?token=fixture')

    def fake_downloads(self, contents):
        def curl(args, **kwargs):
            self.assertEqual(args[:2], ['curl', '-q'])
            self.assertIn('--silent', args)
            self.assertIn('--fail', args)
            for option in ('--proto', '--proto-redir'):
                self.assertEqual(args[args.index(option) + 1], '=https')
            self.assertEqual(kwargs['stdout'], subprocess.DEVNULL)
            self.assertEqual(kwargs['stderr'], subprocess.DEVNULL)
            Path(args[args.index('--output') + 1]).write_bytes(contents[args[-1]])
            return subprocess.CompletedProcess(args, 0)
        return curl

    def test_base_update_and_keys_keep_fixed_filenames(self):
        contents = {self.urls['GAME_URL']: b'PFS0fixture',
                    self.urls['KEYS_URL']: b'synthetic fixture, not keys',
                    self.urls['UPDATE_URL']: b'PFS0update fixture'}
        with patch.object(private.subprocess, 'run', side_effect=self.fake_downloads(contents)):
            folder = self.root / 'inputs'
            args = private.download_inputs(folder, self.urls)
        self.assertEqual(args, [folder, '--keys', folder / 'prod.keys'])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['game.nsp', 'prod.keys', 'update.nsz'])

    def test_optional_keys_and_update(self):
        url = self.urls['GAME_URL']
        with patch.object(private.subprocess, 'run', side_effect=self.fake_downloads({url: b'NUP\x01fixture'})) as curl:
            folder = self.root / 'nup'
            self.assertEqual(private.download_inputs(folder, {'GAME_URL': url}), [folder / 'game.nup'])
            self.assertEqual(curl.call_count, 1)
        with patch.object(private.subprocess, 'run', side_effect=self.fake_downloads({url: b'PFS0fixture'})):
            with self.assertRaisesRegex(private.PrivateBuildError, 'KEYS_URL is required'):
                private.download_inputs(self.root / 'nsp', {'GAME_URL': url})
        contents = {url: b'\0' * 0x100 + b'HEAD', self.urls['KEYS_URL']: b'synthetic fixture'}
        with patch.object(private.subprocess, 'run', side_effect=self.fake_downloads(contents)) as curl:
            folder = self.root / 'xci'
            private.download_inputs(folder, {k: self.urls[k] for k in ('GAME_URL', 'KEYS_URL')})
            self.assertEqual(curl.call_count, 2)
            self.assertTrue((folder / 'game.xci').is_file())

    def test_invalid_or_failed_download_does_not_report_url(self):
        target = self.root / 'game.download'
        url = self.urls['GAME_URL']
        with patch.object(private.subprocess, 'run', return_value=Mock(returncode=22)) as curl:
            with self.assertRaises(private.PrivateBuildError) as cm:
                private.download('GAME_URL', url, target)
            self.assertNotIn(url, str(cm.exception))
            self.assertNotIn('token=', str(cm.exception))
            self.assertFalse(target.exists())
            self.assertEqual(curl.call_args.kwargs['stderr'], subprocess.DEVNULL)
        with patch.object(private.subprocess, 'run') as curl:
            with self.assertRaises(private.PrivateBuildError):
                private.download('GAME_URL', 'http://example.invalid/file', target)
            curl.assert_not_called()
        with patch.object(private.subprocess, 'run', side_effect=self.fake_downloads({url: b'<html>not a file</html>'})):
            with self.assertRaisesRegex(private.PrivateBuildError, 'not a download page'):
                private.download_package('GAME_URL', url, self.root, 'game')

    def test_public_and_private_manual_dispatch_require_a_password(self):
        event = self.root / 'event.json'
        env = dict(GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
                   GITHUB_EVENT_PATH=str(event), RUNNER_TEMP=str(self.root), **self.urls)
        argv = ['private', '--profile', 'Universal_ARM64', '--work', str(self.root / 'work'),
                '--output', str(self.root / 'output')]
        for public in (True, False):
            event.write_text(json.dumps({'repository': {'private': not public}}))
            with self.subTest(public=public), patch.dict(os.environ, env):
                private.require_dispatch()
                for bad in ('', 'short', ' ' * 16):
                    os.environ[private.PASSWORD_SECRET] = bad
                    with patch.object(sys, 'argv', argv), patch.object(ipa, 'require_tools') as require, \
                            patch.object(private, 'build') as build, contextlib.redirect_stderr(io.StringIO()) as error:
                        self.assertEqual(private.main(), 1)
                        require.assert_not_called()
                        build.assert_not_called()
                        self.assertIn('ARTIFACT_PASSWORD', error.getvalue())
                        self.assertNotIn(private.PASSWORD_SECRET, os.environ)
                os.environ.update(self.urls)
                os.environ[private.PASSWORD_SECRET] = self.password.decode()
                with patch.object(sys, 'argv', argv), patch.object(ipa, 'require_tools'), \
                        patch.object(private, 'build') as build, patch.object(os, 'umask'):
                    self.assertEqual(private.main(), 0)
                    build.assert_called_once_with('Universal_ARM64', self.root / 'work', self.root / 'output',
                                                  self.urls, self.password)
                    self.assertTrue(all(name not in os.environ for name in
                                        (*private.SECRET_NAMES, private.PASSWORD_SECRET)))
                os.environ['GITHUB_EVENT_NAME'] = 'pull_request'
                with self.assertRaisesRegex(private.PrivateBuildError, 'manual'):
                    private.require_dispatch()

    def test_password_preflight_runs_without_downloads_or_tools(self):
        env = dict(GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
                   ARTIFACT_PASSWORD=self.password.decode(), **self.urls)
        with patch.dict(os.environ, env), patch.object(sys, 'argv', ['private', '--check-artifact-password']), \
                patch.object(ipa, 'require_tools') as require, patch.object(private, 'build') as build, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(private.main(), 0)
            require.assert_not_called()
            build.assert_not_called()
            self.assertNotIn(self.password.decode(), output.getvalue())
            self.assertTrue(all(name not in os.environ for name in (*private.SECRET_NAMES, private.PASSWORD_SECRET)))

    def test_missing_aes_dependency_fails_before_download(self):
        work, output = self.root / 'work', self.root / 'output'
        with patch.object(private, 'load_aes_zip', side_effect=private.PrivateBuildError('missing AES ZIP')), \
                patch.object(private, 'download_inputs') as download:
            with self.assertRaisesRegex(private.PrivateBuildError, 'missing AES ZIP'):
                private.build('Universal_ARM64', work, output, self.urls, self.password)
            download.assert_not_called()
        self.assertFalse(work.exists())
        self.assertFalse(output.exists())

    def test_romfs_selection_uses_framework_identity_not_version_or_filename(self):
        work = self.root / 'work'
        for version, name, content in [('v0', 'RomFS.img', b'old'), ('v99', 'RomFS.img', b'other'),
                                       ('v77', 'RomFS.defaults.img', b'correct')]:
            path = work / 'extract' / version / name
            path.parent.mkdir(parents=True)
            path.write_bytes(content)
        romfs = Mock(identity=lambda path: Path(path).read_bytes(), same_identity=lambda a, b: a == b)
        with patch.object(ipa, 'load_romfs_image', return_value=romfs):
            self.assertEqual(private.matching_image(work, {'romfs_identity': b'correct'}),
                             work / 'extract/v77/RomFS.defaults.img')
            with self.assertRaisesRegex(private.PrivateBuildError, 'No extracted RomFS'):
                private.matching_image(work, {'romfs_identity': b'missing'})

    def test_framework_build_uses_profile_and_scoped_seed_cache(self):
        for profile in ipa.PROFILES:
            with self.subTest(profile=profile):
                root = self.root / profile
                framework = root / 'frameworks/DmGame0100000000000000.framework'
                framework.mkdir(parents=True)
                flags = f'{ipa.core_flags(profile)} -include Gen/framework/objc_namespace.h'
                settings = [{'target': 'DmShellGame', 'buildSettings': dict(
                    OTHER_CFLAGS=flags, OTHER_CPLUSPLUSFLAGS=flags, GCC_OPTIMIZATION_LEVEL='3',
                    SWIFT_OPTIMIZATION_LEVEL='-O', LLVM_LTO='NO')}]
                with patch.object(ipa, 'run', side_effect=[None, json.dumps(settings)]) as run, \
                        patch.object(ipa, 'manifest_for', return_value={'romfs_identity': 'fixture'}):
                    result, _ = ipa.compile_game_framework(
                        profile, root, root / 'inputs', '--keys', root / 'prod.keys')
                self.assertEqual(result, framework)
                args = run.call_args_list[0].args
                for flag, expected in [('--shell-framework', root / 'frameworks'), ('--romfs', 'separate'),
                                       ('--work-dir', root / 'work'), ('--seed-cache-dir', root / 'seed-cache'),
                                       ('--keys', root / 'prod.keys')]:
                    self.assertEqual(args[args.index(flag) + 1], expected)
                for call in run.call_args_list:
                    env = call.kwargs['env']
                    self.assertEqual(env['NX2APPLE_EXPECT_CORE_FLAGS'], ipa.core_flags(profile))
                    config = Path(env['XCODE_XCCONFIG_FILE']).read_text()
                    self.assertIn('LLVM_LTO[sdk=iphoneos*] = NO', config)
                    self.assertNotIn('LLVM_LTO[sdk=iphoneos*] = YES', config)

    @unittest.skipUnless(HAS_AES_ZIP, 'install tools/requirements-ipa.txt for AES ZIP tests')
    def test_success_stages_only_encrypted_ipa_and_romfs_zips_and_removes_work(self):
        # Initialize the crypto backend before the download-only subprocess mock.
        private.load_aes_zip()
        work, output = self.root / 'work', self.root / 'output'
        title = '0100000000000000'
        contents = {self.urls['GAME_URL']: b'PFS0fixture', self.urls['KEYS_URL']: b'fixture',
                    self.urls['UPDATE_URL']: b'PFS0fixture'}

        def compile_framework(profile, root, *inputs, log=None):
            self.assertTrue(inputs[-1].is_file())
            self.assertIsNotNone(log)
            image = root / 'work/extract/v1/RomFS.img'
            image.parent.mkdir(parents=True)
            image.write_bytes(b'fixture romfs')
            framework = root / 'frameworks' / f'DmGame{title}.framework'
            framework.mkdir(parents=True)
            (root / 'seed-cache').mkdir()
            return framework, {'title_id': title, 'romfs_identity': 'fixture'}

        def prepare(root, framework_dir, manifest, image, *, consume_image):
            self.assertTrue(consume_image)
            target = root / 'DeviceData/games' / title / 'romfs.img'
            target.parent.mkdir(parents=True)
            image.rename(target)
            return target

        def archive(profile, root, framework, *, standalone=False, log=None):
            self.assertTrue(standalone)
            self.assertIsNotNone(log)
            self.assertFalse((work / 'inputs').exists(), 'delete downloaded inputs before archiving')
            artifacts = root / 'artifacts'
            artifacts.mkdir()
            path = artifacts / f'NX2Apple-{profile}-standalone-slim-unsigned.ipa'
            with zipfile.ZipFile(path, 'w') as zip:
                zip.writestr(f'Payload/DmShell.app/Frameworks/{framework.name}/{framework.stem}', b'fixture')
            (artifacts / 'Runtime.entitlements').touch()
            return path

        romfs = Mock(identity=lambda path: 'fixture', same_identity=lambda a, b: a == b)
        with patch.dict(os.environ), \
                patch.object(private.subprocess, 'run', side_effect=self.fake_downloads(contents)), \
                patch.object(ipa, 'compile_game_framework', side_effect=compile_framework), \
                patch.object(ipa, 'load_romfs_image', return_value=romfs), \
                patch.object(ipa, 'prepare_device_data', side_effect=prepare), \
                patch.object(ipa, 'archive_shell', side_effect=archive):
            private.build('Universal_ARM64', work, output, self.urls, self.password)
        self.assertFalse(work.exists())
        ipa_zip = output / 'artifacts/NX2Apple-Universal_ARM64-standalone-slim-unsigned-encrypted.zip'
        romfs_zip = output / 'DeviceData/NX2Apple-Universal_ARM64-romfs-encrypted.zip'
        self.assertEqual(sorted(p for p in output.rglob('*') if p.is_file()), sorted([ipa_zip, romfs_zip]))

        aes_zip = private.load_aes_zip()
        ipa_name = 'NX2Apple-Universal_ARM64-standalone-slim-unsigned.ipa'
        romfs_name = f'games/{title}/romfs.img'
        for path, names in ((ipa_zip, [ipa_name, 'Runtime.entitlements']), (romfs_zip, [romfs_name])):
            with self.subTest(path=path.name), aes_zip.AESZipFile(path) as archive:
                self.assertEqual(sorted(archive.namelist()), sorted(names))
                for member in archive.infolist():
                    self.assertTrue(member.flag_bits & 1)
                    self.assertEqual(member.wz_aes_strength, 3)
                    with self.assertRaises(RuntimeError):
                        archive.read(member.filename)
                archive.setpassword(b'wrong-fixture-password')
                with self.assertRaises(RuntimeError):
                    archive.read(names[0])
                archive.setpassword(self.password)
                self.assertIsNone(archive.testzip())
                if path == ipa_zip:
                    with zipfile.ZipFile(io.BytesIO(archive.read(ipa_name))) as ipa_archive:
                        fw = f'DmGame{title}'
                        self.assertIn(f'Payload/DmShell.app/Frameworks/{fw}.framework/{fw}', ipa_archive.namelist())
                        self.assertFalse(any('romfs.img' in n.lower() for n in ipa_archive.namelist()))
                else:
                    self.assertEqual(archive.read(romfs_name), b'fixture romfs')

    @unittest.skipUnless(HAS_AES_ZIP, 'install tools/requirements-ipa.txt for AES ZIP tests')
    def test_zip64_encryption_for_large_romfs(self):
        from pyzipper import zipfile as aes_zipfile
        source = self.root / 'source'
        source.mkdir()
        fixture = b'synthetic contents' * 128
        (source / 'romfs.img').write_bytes(fixture)
        destination = self.root / 'large.zip'
        # Lower the ZIP64 threshold so this tests the large-file path without
        # allocating a multi-gigabyte fixture.
        with patch.object(aes_zipfile, 'ZIP64_LIMIT', 256):
            private.write_encrypted_zip(source, destination, self.password)
        with private.load_aes_zip().AESZipFile(destination) as archive:
            archive.setpassword(self.password)
            info = archive.getinfo('romfs.img')
            self.assertGreaterEqual(info.extract_version, 45)
            self.assertEqual(info.wz_aes_strength, 3)
            self.assertEqual(archive.read(info.filename), fixture)

    def test_encryption_failure_removes_both_staged_outputs(self):
        root, output = self.root / 'build', self.root / 'output'

        def first_zip_then_fail(source, destination, password):
            if destination.parent.name == 'artifacts':
                destination.write_bytes(b'fixture partial output')
            else:
                raise private.PrivateBuildError('simulated encryption failure')
        with patch.object(private, 'write_encrypted_zip', side_effect=first_zip_then_fail):
            with self.assertRaisesRegex(private.PrivateBuildError, 'encryption failure'):
                private.stage_encrypted_artifacts('Universal_ARM64', root, output, self.password)
        self.assertFalse(output.exists())

    def test_failure_removes_inputs_logs_and_work(self):
        work, output = self.root / 'work', self.root / 'output'
        contents = {self.urls['GAME_URL']: b'PFS0fixture', self.urls['KEYS_URL']: b'fixture',
                    self.urls['UPDATE_URL']: b'PFS0fixture'}
        with patch.dict(os.environ), patch.object(private, 'load_aes_zip'), \
                patch.object(private.subprocess, 'run', side_effect=self.fake_downloads(contents)), \
                patch.object(ipa, 'compile_game_framework', side_effect=subprocess.CalledProcessError(1, ['fixture'])):
            with self.assertRaises(subprocess.CalledProcessError):
                private.build('Universal_ARM64', work, output, self.urls, self.password)
        self.assertFalse(work.exists())
        self.assertFalse(output.exists())

    def test_slim_ipa_rejects_romfs_and_downloaded_inputs(self):
        framework = self.root / 'DmGame0100000000000000.framework'
        path = self.root / 'fixture.ipa'
        for leaked in ('romfs.img', 'RomFS.defaults.img', 'prod.keys', 'game.nsp', 'aoc/1.img'):
            with self.subTest(leaked=leaked):
                with zipfile.ZipFile(path, 'w') as zip:
                    zip.writestr(f'Payload/DmShell.app/Frameworks/{framework.name}/{framework.stem}', b'fixture')
                    zip.writestr(f'Payload/DmShell.app/{leaked}', b'fixture')
                with self.assertRaisesRegex(private.PrivateBuildError, 'Unexpected game data'):
                    private.check_slim_ipa(path, framework)


if __name__ == '__main__':
    unittest.main()
