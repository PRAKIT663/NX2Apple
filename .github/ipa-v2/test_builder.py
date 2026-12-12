import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

import pyzipper
import builder as v

ENGINE = Path.cwd()
sys.path.insert(0, str(ENGINE/'dm/tools'))
import romfs_image


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)
        self.profile = v.Profile.read({})

    def test_devices(self):
        self.assertEqual(self.profile.height, '540')
        self.assertEqual(self.profile.switches()['DM_NVN_UPLOAD_SRC_MB'], '32')
        p = v.Profile.read(dict(DEVICE=v.NEWER, CAPTURE='true', COMPACT='true', TITLE=''))
        self.assertEqual(p.height, '720')
        self.assertNotIn('DM_NVN_UPLOAD_SRC_MB', p.switches())
        self.assertIn('DM_NVN_SHDUMP', p.switches())
        self.assertIn('DM_GL_CAPTURE', p.switches())
        self.assertEqual(p.args(), ['--show-fps', '--gpu', 'none'])
        self.assertNotIn('DM_TEST_NO_BC', p.switches())

    def test_invalid(self):
        for bad in [dict(HEIGHT='0'), dict(DEVICE='any'), dict(TITLE='--help'),
                    dict(TITLE='1'*16+'\nBAD=1'), dict(CAPTURE='1'), dict(MEMORY='maybe')]:
            with self.assertRaises(ValueError):
                v.Profile.read(bad)
        with self.assertRaises(RuntimeError):
            v.once('twice twice', 'twice', 'replacement')

    def test_configure_pinned_tree(self):
        for height in v.HEIGHTS:
            root = self.tmp/height
            root.mkdir()
            files = ['dm/games/settings.tsv', 'dm/ios/Sources', 'scripts/build_ipa_from_nsp.py',
                     f'dm/games/{v.SMASH}/game.tsv']
            archive = subprocess.check_output(['git','archive','HEAD',*files], cwd=ENGINE)
            subprocess.run(['tar','-xf','-'], cwd=root, input=archive, check=True)
            subprocess.run(['git','init','-q'], cwd=root, check=True)
            smash = height in ('480','540')
            p = v.Profile.read(dict(TITLE=v.SMASH if smash else '', HEIGHT=height,
                                    CAPTURE='true' if smash else 'false', MEMORY='off'))
            v.configure(root, self.tmp, p)
            table = (root/'dm/games/settings.tsv').read_text()
            row, = [s for s in table.splitlines() if s.startswith('DM_SMASH_OUTPUT_HEIGHT\t')]
            self.assertEqual(row.split('\t')[3], height)
            src = (root/'scripts/build_ipa_from_nsp.py').read_text()
            self.assertEqual('V2_PATCHER' in src, smash)
            self.assertEqual('CapturedGL' in (root/'dm/ios/Sources/main.m').read_text(), smash)
            self.assertEqual('_smashRing' in (root/'dm/ios/Sources/DmGamepad.m').read_text(), smash)
            self.assertIn('image.path', src)

    def test_archive(self):
        f = self.tmp/'example'
        f.write_bytes(os.urandom(32768))
        out = self.tmp/'archive.zip'
        with self.assertRaises(ValueError):
            v.encrypt(f, out, 'example', b'')
        v.encrypt(f, out, 'example', b'test-password')
        with pyzipper.AESZipFile(out) as z:
            with self.assertRaises(RuntimeError):
                z.read('example', pwd=b'wrong')
            self.assertEqual(z.read('example', pwd=b'test-password'), f.read_bytes())

    def test_identity(self):
        img = self.tmp/'romfs.img'
        img.write_bytes(romfs_image.HEAD.pack(romfs_image.MAGIC,32,8,0) + b'12345678')
        prefix = 'Payload/Synthetic.app/'
        with zipfile.ZipFile(self.tmp/'NxNative.ipa','w') as z:
            z.writestr(prefix+'Info.plist', plistlib.dumps(dict(CFBundleExecutable='Synthetic')))
            z.writestr(prefix+'Synthetic',b'synthetic')
            z.writestr(prefix+'romfs.id',romfs_image.identity(img, v.SMASH))
            z.writestr(prefix+'dm/env.txt',''.join(f'{k}={x}\n' for k,x in self.profile.switches().items()))
            z.writestr(prefix+'dm/launcher.json',json.dumps(dict(settings=[
                dict(env='DM_SMASH_OUTPUT_HEIGHT',default='540'),dict(env='DM_OPMODE',default='0')])))
        self.assertEqual(v.verify(ENGINE,self.tmp,self.profile,img)['image_bytes'],40)
        img.write_bytes(img.read_bytes()[:-1]+b'9')
        with self.assertRaisesRegex(ValueError,'identity mismatch'):
            v.verify(ENGINE,self.tmp,self.profile,img)

    def test_report(self):
        (self.tmp/'packer.log').write_text('secret link\n35,011 of 35,012 shaders ready\n')
        v.report(self.tmp,self.profile)
        text = (self.tmp/'diagnostics.json').read_text()
        self.assertNotIn('secret link',text)
        self.assertEqual(json.loads(text)['shaders_ready'],35011)


if __name__ == '__main__':
    unittest.main()
