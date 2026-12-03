"""Synthetic archive and workflow contract tests (no games or credentials)."""
import json
import os
from pathlib import Path
import plistlib
import stat
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import build_private_ipa as ipa


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def archive(self, entries):
        path = self.root / 'input.zip'
        with zipfile.ZipFile(path, 'w') as z:
            for name, content in entries:
                z.writestr(name, content)
        return path

    def test_download_type_is_detected_by_content_not_filename(self):
        zip_path = self.archive([('seed/seed.json', b'{}'), ('romfs.img', b'fixture')])
        renamed = zip_path.rename(self.root / 'download.nsp')
        ipa.validate_downloaded_archive(renamed)
        package = self.root / 'download.zip'
        package.write_bytes(b'PFS0' + bytes(16))  # synthetic header, not game data
        with self.assertRaisesRegex(ValueError, 'Raw NSP/PFS0 package detected'):
            ipa.validate_downloaded_archive(package)
        for content in (b'<html>download page</html>', b'not an archive', b'PK\x03\x04'):
            with self.subTest(content=content):
                package.write_bytes(content)
                with self.assertRaisesRegex(ValueError, 'not a valid prepared seed ZIP'):
                    ipa.validate_downloaded_archive(package)

    def test_unsupported_download_stops_before_compile_and_cleans_scratch(self):
        output = self.root / 'output'
        paths = []
        def download(url, path):
            self.assertTrue(path.is_relative_to(output))
            path.write_bytes(b'PFS0' + bytes(16))
            paths.append(path)
        with patch.object(ipa, 'dispatch_url', return_value='https://example.com/download'), \
             patch.object(ipa, 'require_tools'), patch.object(ipa, 'download', side_effect=download), \
             patch.object(ipa, 'check_core') as core_check, patch.object(ipa, 'build_split_game') as game, \
             patch.object(ipa.os, 'umask'), patch.object(sys, 'argv', [
                 'build_private_ipa.py', '--profile', 'Universal_ARM64', '--output', str(output)]):
            self.assertEqual(ipa.main(), 1)
            core_check.assert_not_called()
            game.assert_not_called()
        self.assertEqual(len(paths), 1)
        self.assertFalse(paths[0].parent.exists())
        self.assertFalse((output / 'romfs').exists())
        self.assertEqual(list((output / 'ipa').iterdir()), [])

    def test_prepared_download_is_removed_before_build_and_scratch_cleaned_after(self):
        archive = self.archive([('seed/seed.json', b'{}'), ('romfs.img', b'fixture')])
        output = self.root / 'output'
        paths = []
        events = []
        def download(url, path):
            paths.append(path)
            path.write_bytes(archive.read_bytes())
        def inspect(seed, image):
            self.assertFalse(paths[0].exists())
            self.assertTrue((seed / 'seed.json').is_file())
            self.assertEqual(image.read_bytes(), b'fixture')
            events.append('inspect')
            return {'title_id': '0100000000000000'}
        def core(profile):
            events.append('core')
        def build(profile, scratch, destination, seed, image, meta):
            self.assertTrue(seed.is_relative_to(scratch))
            self.assertTrue(image.is_relative_to(scratch))
            events.append('build')
            artifact = destination / 'ipa' / 'game.ipa'
            artifact.write_bytes(b'synthetic')
            data = destination / 'romfs' / meta['title_id'] / 'romfs.img'
            data.parent.mkdir(parents=True)
            data.write_bytes(image.read_bytes())
            return artifact
        with patch.object(ipa, 'dispatch_url', return_value='https://example.com/download'), \
             patch.object(ipa, 'require_tools'), patch.object(ipa, 'download', side_effect=download), \
             patch.object(ipa, 'inspect_seed', side_effect=inspect), patch.object(ipa, 'check_core', side_effect=core), \
             patch.object(ipa, 'build_split_game', side_effect=build), patch.object(ipa.os, 'umask'), \
             patch.object(ipa.shutil, 'disk_usage', return_value=type('Space', (), {'free': 100 * 2**30})()), \
             patch.object(sys, 'argv', ['build_private_ipa.py', '--profile', 'A16_Optimized', '--output', str(output)]):
            self.assertEqual(ipa.main(), 0)
        self.assertEqual(events, ['inspect', 'core', 'build'])
        self.assertFalse(paths[0].parent.exists())
        self.assertEqual({p.name for p in output.iterdir()}, {'ipa', 'romfs'})
        self.assertTrue((output / 'ipa/game.ipa').is_file())
        self.assertTrue((output / 'romfs/0100000000000000/romfs.img').is_file())

    def test_valid_archive_is_extracted_outside_checkout(self):
        archive = self.archive([('seed/seed.json', b'{}'), ('seed/ExeFS/main', b'test'),
                                ('romfs.img', b'fixture')])
        with patch.object(ipa.shutil, 'disk_usage', return_value=type('Space', (), {'free': 100 * 2**30})()):
            seed, image = ipa.unpack_seed(archive, self.root / 'extracted')
        self.assertEqual((seed / 'ExeFS/main').read_bytes(), b'test')
        self.assertEqual(image.read_bytes(), b'fixture')

    def test_archive_refuses_unsafe_members_before_extraction(self):
        symlink = zipfile.ZipInfo('seed/link')
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ('../outside', 'seed/../outside', '/seed/main', 'seed/ExeFS\\main',
                     'seed/profile/patches.py', 'seed/keys/prod.keys', 'seed/evil.sh',
                     'seed/other.nsp', 'seed/apple.p12', symlink):
            with self.subTest(name=name):
                archive = self.archive([('seed/seed.json', b'{}'), (name, b'bad')])
                with self.assertRaises(ValueError):
                    ipa.unpack_seed(archive, self.root / 'extracted')
                self.assertFalse((self.root / 'extracted').exists())

    def test_archive_refuses_case_and_prefix_collisions(self):
        for entries in (
            [('seed/ExeFS/main', b'1'), ('seed/exefs/sdk', b'2')],
            [('seed/ExeFS', b'1'), ('seed/ExeFS/main', b'2')],
        ):
            with self.subTest(entries=entries):
                archive = self.archive(entries)
                with self.assertRaises(ValueError):
                    ipa.unpack_seed(archive, self.root / 'extracted')

    def test_expansion_budget(self):
        archive = self.archive([('seed/ExeFS/main', b'1234567890')])
        with patch.object(ipa, 'MAX_EXPANDED', 5):
            with self.assertRaisesRegex(ValueError, 'expanded size'):
                ipa.unpack_seed(archive, self.root / 'extracted')

    def test_url_and_private_dispatch_guards(self):
        self.assertEqual(ipa.validate_url('https://example.com/seed.zip?download=1'),
                         'https://example.com/seed.zip?download=1')
        for value in ('http://example.com/seed.zip', 'file:///tmp/seed.zip',
                      'https://user:pwd@example.com/seed.zip', 'https://example.com/a\nb'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ipa.validate_url(value)
        event_file = self.root / 'event.json'
        env = dict(GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
                   GITHUB_EVENT_PATH=str(event_file), GITHUB_REPOSITORY='owner/private')
        for private, url in ((False, ''), (True, 'https://example.com/a.zip'), (False, 'https://example.com/a.zip')):
            event_file.write_text(json.dumps({'repository': {'private': private, 'full_name': 'owner/private'},
                                              'inputs': {'game_seed_url': url}}))
            with patch.dict(os.environ, env):
                if url and not private:
                    with self.assertRaisesRegex(ValueError, 'private repository'):
                        ipa.dispatch_url()
                else:
                    self.assertEqual(ipa.dispatch_url(), url)

    def test_download_public_address_guard(self):
        def addr(value):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, '', (value, 443))
        with patch.object(ipa.socket, 'getaddrinfo', return_value=[addr('93.184.216.34')]):
            self.assertEqual(ipa.public_address('https://example.com/a.zip'), ('example.com', '93.184.216.34'))
        with patch.object(ipa.socket, 'getaddrinfo', return_value=[addr('93.184.216.34'), addr('127.0.0.1')]):
            with self.assertRaisesRegex(ValueError, 'public IP'):
                ipa.public_address('https://example.com/a.zip')

    def test_empty_input_uses_modern_shell_for_both_profiles(self):
        scratch_dirs = []
        def modern(profile, root):
            scratch_dirs.append(root.parent)
            root.mkdir()
            path = root / 'shell.ipa'
            path.write_bytes(b'synthetic')
            return path
        with patch.object(ipa, 'dispatch_url', return_value=''), patch.object(ipa, 'require_tools'), \
             patch.object(ipa, 'check_core') as core_check, patch.object(ipa, 'verify_shell_ipa'), \
             patch.object(ipa, 'archive_shell', side_effect=modern) as modern_archive, patch.object(ipa.os, 'umask'):
            for profile in ipa.PROFILES:
                out = self.root / profile
                with patch.object(sys, 'argv', ['build_private_ipa.py', '--profile', profile,
                                                '--output', str(out)]):
                    self.assertEqual(ipa.main(), 0)
                self.assertEqual({f.name for f in (out / 'ipa').iterdir()}, {'shell.ipa', 'Runtime.entitlements'})
                self.assertFalse((out / 'romfs').exists())
        self.assertEqual(core_check.call_count, 2)
        self.assertEqual(modern_archive.call_count, 2)
        self.assertTrue(all(not path.exists() for path in scratch_dirs))

    def write_shell(self, path, minimum='26.0', framework=None, game_data=False):
        with zipfile.ZipFile(path, 'w') as z:
            info = {'MinimumOSVersion': minimum, 'CFBundleExecutable': 'DmShell'}
            if framework:
                info.update(ipa.standalone_metadata(framework)[0])
                for key in ('CFBundleIcons', 'CFBundleIcons~ipad'):
                    info[key] = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['AppIcon60x60']}}
                for name in ('AppIcon60x60@2x.png', 'AppIcon60x60@3x.png', 'AppIcon76x76@2x.png', 'AppIcon83.5x83.5@2x.png'):
                    z.writestr('Payload/DmShell.app/' + name, b'icon fixture')
            z.writestr('Payload/DmShell.app/Info.plist', plistlib.dumps(info))
            z.writestr('Payload/DmShell.app/DmShell', b'fixture')
            if framework:
                root = 'Payload/DmShell.app/Frameworks/' + framework.name
                z.writestr(root + '/' + framework.stem, b'fixture framework')
                z.write(framework / 'game.manifest.json', root + '/game.manifest.json')
            if game_data:
                z.writestr('Payload/DmShell.app/romfs.img', b'forbidden bundled game data')

    def fixture_framework(self, parent):
        title = '010015100B514000'
        framework = parent / f'DmGame{title}.framework'
        framework.mkdir(parents=True)
        (framework / framework.stem).write_bytes(b'fixture')
        manifest = dict(title_id=title, framework=framework.name, loader='FH',
                        framework_executable=framework.stem, min_os='26.0', name='Example Game', display_version='2.3.4')
        (framework / 'icon.png').write_bytes(b'icon fixture')
        (framework / 'Info.plist').write_bytes(plistlib.dumps(
            {'CFBundleExecutable': framework.stem, 'MinimumOSVersion': '26.0'}))
        (framework / 'game.manifest.json').write_text(json.dumps(manifest))
        return framework

    def test_ipa_verifies_framework_and_rejects_bundled_romfs(self):
        path = self.root / 'app.ipa'
        framework = self.fixture_framework(self.root)
        self.write_shell(path, framework=framework)
        ipa.verify_shell_ipa(path, framework=framework)
        with zipfile.ZipFile(path, 'a') as z:
            z.writestr('Payload/DmShell.app/Frameworks/DmGame0100000000000000.framework/other', b'fixture')
        with self.assertRaisesRegex(ValueError, 'exactly one game framework'):
            ipa.verify_shell_ipa(path, framework=framework)
        self.write_shell(path, minimum='17.0', framework=framework)
        with self.assertRaisesRegex(ValueError, 'deployment target'):
            ipa.verify_shell_ipa(path, framework=framework)
        self.write_shell(path, game_data=True)
        with self.assertRaisesRegex(ValueError, 'published separately'):
            ipa.verify_shell_ipa(path)
        self.write_shell(path)
        with self.assertRaisesRegex(ValueError, 'metadata does not match'):
            ipa.verify_shell_ipa(path, framework=framework)

    def test_game_build_routes_to_two_separate_outputs(self):
        scratch = self.root / 'scratch'
        scratch.mkdir()
        output = self.root / 'output'
        (output / 'ipa').mkdir(parents=True)
        title = '010015100B514000'
        def game(profile, work, seed, image, **kwargs):
            self.assertEqual(kwargs['gpu'], 'none')
            self.assertEqual(kwargs['engine'], scratch / 'game-engine')
            framework = self.fixture_framework(work / 'frameworks')
            data = work / 'DeviceData' / 'games' / title / 'romfs.img'
            data.parent.mkdir(parents=True)
            data.write_bytes(b'synthetic image with shader trailer')
            return framework
        def shell(profile, root, framework, **kwargs):
            self.assertEqual(kwargs['engine'], scratch / 'game-engine')
            self.assertTrue(kwargs['standalone'])
            root.mkdir()
            path = root / 'app.ipa'
            self.write_shell(path, framework=framework)
            return path
        def commands(*args, **kwargs):
            if args[0] == 'xcrun':
                return 'arm64' if args[1] == 'lipo' else '    minos 26.0\n'
            return ''

        with patch.object(ipa, 'build_game', side_effect=game), patch.object(ipa, 'archive_shell', side_effect=shell), \
             patch.object(ipa, 'run', side_effect=commands):
            artifact = ipa.build_split_game('Universal_ARM64', scratch, output, self.root / 'seed',
                                            self.root / 'romfs.img', {'title_id': title})
        self.assertEqual(artifact, output / 'ipa/NX2Apple-010015100B514000-Universal_ARM64-slim-unsigned.ipa')
        self.assertEqual((output / 'romfs' / title / 'romfs.img').read_bytes(),
                         b'synthetic image with shader trailer')
        with zipfile.ZipFile(artifact) as z:
            self.assertFalse(any('romfs.img' in name for name in z.namelist()))

@unittest.skipUnless((ipa.ENGINE / 'dm/tools/romfs_image.py').is_file(), 'sync engine first')
class SeedTests(unittest.TestCase):
    def test_matching_seed_validates_romfs_identity_without_modifying_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / 'seed'
            (seed / 'ExeFS').mkdir(parents=True)
            (seed / 'ExeFS/main').write_bytes(b'synthetic')
            (seed / 'ExeFS/main.npdm').write_bytes(b'synthetic fixture')
            (seed / 'shader/pkg').mkdir(parents=True)
            (seed / 'shader/ios').mkdir(parents=True)
            romfs = ipa.load_romfs_image()
            src = root / 'data'
            src.mkdir()
            (src / 'fixture.txt').write_text('Synthetic data, not a game')
            img = root / 'romfs.img'
            romfs.pack(src, img)
            identity = romfs.identity(img)
            shader = root / 'shader'
            shader.mkdir()
            (shader / 'gl_shaders.metallib').write_bytes(b'synthetic')
            romfs.append_msl(img, shader, gfx_api='gl')
            original = img.read_bytes()
            meta = dict(schema=1, title_id='010015100B514000', base_title_id='010015100B514000',
                        profile_id='010015100B514000', pkg_ver='v0', profile_kind='registered',
                        gfx_api='gl', romfs_identity=identity)
            (seed / 'seed.json').write_text(json.dumps(meta))
            self.assertEqual(ipa.inspect_seed(seed, img), meta)
            self.assertEqual(img.read_bytes(), original)
            (seed / 'seed.json').write_text(json.dumps(dict(meta, has_aoc=True)))
            with self.assertRaisesRegex(ValueError, 'single-game'):
                ipa.inspect_seed(seed, img)


if __name__ == '__main__':
    unittest.main()
