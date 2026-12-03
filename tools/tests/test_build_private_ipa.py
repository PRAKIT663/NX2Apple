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

    def test_empty_input_preserves_modern_shell_and_selects_legacy_library(self):
        scratch_dirs = []
        def modern(profile, root):
            scratch_dirs.append(root.parent)
            root.mkdir()
            path = root / 'shell.ipa'
            path.write_bytes(b'synthetic')
            return path
        def legacy(engine, scratch, output):
            scratch_dirs.append(scratch)
            path = output / 'legacy.ipa'
            path.write_bytes(b'synthetic')
            return path
        with patch.object(ipa, 'dispatch_url', return_value=''), patch.object(ipa, 'require_tools'), \
             patch.object(ipa, 'check_core') as modern_check, patch.object(ipa, 'check_legacy') as legacy_check, \
             patch.object(ipa, 'archive_shell', side_effect=modern) as modern_archive, \
             patch.object(ipa, 'archive_legacy_shell', side_effect=legacy) as legacy_archive, \
             patch.object(ipa.os, 'umask'):
            for profile, filename in (('A16_Optimized', 'shell.ipa'), ('Universal_ARM64', 'legacy.ipa')):
                out = self.root / profile
                with patch.object(sys, 'argv', ['build_private_ipa.py', '--profile', profile,
                                                '--legacy-engine', str(self.root / 'legacy-engine'),
                                                '--output', str(out)]):
                    self.assertEqual(ipa.main(), 0)
                self.assertEqual({f.name for f in out.iterdir()}, {filename, 'Runtime.entitlements'})
        self.assertEqual(modern_check.call_count, 1)
        self.assertEqual(legacy_check.call_count, 1)
        self.assertEqual(modern_archive.call_count, 1)
        self.assertEqual(legacy_archive.call_count, 1)
        self.assertTrue(all(not path.exists() for path in scratch_dirs))

    def test_ipa_verifies_payload_not_just_requested_target(self):
        path = self.root / 'app.ipa'
        def write(minimum, game):
            with zipfile.ZipFile(path, 'w') as z:
                z.writestr('Payload/DmIOS.app/Info.plist', plistlib.dumps(
                    {'MinimumOSVersion': minimum, 'CFBundleExecutable': 'DmIOS'}))
                z.writestr('Payload/DmIOS.app/DmIOS', b'fixture')
                if game:
                    z.writestr('Payload/DmIOS.app/romfs.img', b'data')
                    z.writestr('Payload/DmIOS.app/Frameworks/DmGame.framework/DmGame', b'framework')
        write('26.0', True)
        ipa.verify_ipa(path, '26.0', game=True, framework=True)
        with self.assertRaisesRegex(ValueError, 'deployment target'):
            ipa.verify_ipa(path, '17.0', game=True)
        write('17.0', False)
        with self.assertRaisesRegex(ValueError, 'bundled game data'):
            ipa.verify_ipa(path, '17.0', game=True)


@unittest.skipUnless((ipa.ENGINE / 'dm/tools/romfs_image.py').is_file(), 'sync engine first')
class SeedTests(unittest.TestCase):
    def test_matching_seed_and_legacy_dump_preserve_input_and_strip_modern_trailer(self):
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
            clean = img.read_bytes()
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
            dump = ipa.legacy_dump(seed, img, meta, root / 'dump')
            self.assertEqual((dump / 'base/romfs.img').read_bytes(), clean)
            self.assertEqual((dump / 'base/exefs/main').read_bytes(), b'synthetic')
            self.assertEqual(img.read_bytes(), original)
            (seed / 'seed.json').write_text(json.dumps(dict(meta, has_aoc=True)))
            with self.assertRaisesRegex(ValueError, 'single-game'):
                ipa.inspect_seed(seed, img)


if __name__ == '__main__':
    unittest.main()
