import json
from pathlib import Path
import plistlib
import tempfile
import unittest
import zipfile

import naruto as n
from builder import NEWER


class Tests(unittest.TestCase):
    def test_presets(self):
        p, height = n.read(dict(TITLE=n.TITLE))
        self.assertEqual(height, '0')
        self.assertEqual(p.switches()['DM_NVN_UPLOAD_SRC_MB'], '32')
        self.assertEqual(n.read(dict(TITLE=n.TITLE, DEVICE=NEWER))[1], '720')
        for h in n.HEIGHTS:
            self.assertEqual(n.read(dict(TITLE=n.TITLE, HEIGHT=h))[1], h)
        with self.assertRaises(ValueError):
            n.read(dict(TITLE='01006A800016E000'))

    def test_device(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            manifest = tmp/'dm/games/01003F800CF5C000/gl_capture.tsv'
            manifest.parent.mkdir(parents=True)
            blobs = [str(i).encode() for i in range(387)]
            files = {hashlib.sha256(b).hexdigest()[:16]+'.frag':b for b in blobs}
            manifest.write_text('\n'.join(files))
            for mode in ('good','bad','partial'):
                dest = tmp/mode
                dest.mkdir()
                with zipfile.ZipFile(tmp/'capture.zip','w') as z:
                    for name,data in files.items():
                        if mode == 'partial' and data == b'0':
                            continue
                        z.writestr('CapturedGL/'+name, data if mode != 'bad' else b'bad')
                    z.writestr('../../extra',b'unexpected')
                if mode == 'good':
                    n.import_gl(tmp, dest, tmp/'capture.zip')
                    self.assertEqual(len(list((dest/'validated-gl').iterdir())),387)
                else:
                    with self.assertRaises(ValueError):
                        n.import_gl(tmp, dest, tmp/'capture.zip')
                self.assertFalse((tmp/'extra').exists())

    def test_menu(self):
        p, height = n.read(dict(TITLE=n.TITLE, HEIGHT='1080', CAPTURE='true'))
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            image = tmp/'GameFiles/romfs.img'
            image.parent.mkdir()
            image.write_bytes(b'fixture')
            (tmp/'naruto-romfs.path').write_text(str(image))
            def fixture(options, switches):
                with zipfile.ZipFile(tmp/'NxNative.ipa', 'w') as z:
                    root = 'Payload/Naruto.app/'
                    z.writestr(root+'Info.plist', plistlib.dumps(dict(MinimumOSVersion='26.0')))
                    z.writestr(root+'dm/env.txt', ''.join(f'{k}={v}\n' for k,v in switches.items()))
                    row = dict(env='DM_NARUTO_OUTPUT', default=height, options=[[k,k] for k in options])
                    z.writestr(root+'dm/launcher.json', json.dumps(dict(settings=[row])))
            options = ['-1','0',*n.HEIGHTS]
            fixture(options, p.switches())
            n.verify(tmp, p, height)
            fixture(options[:-1], p.switches())
            with self.assertRaises(ValueError):
                n.verify(tmp, p, height)
            fixture(options, {})
            with self.assertRaises(ValueError):
                n.verify(tmp, p, height)


if __name__ == '__main__':
    unittest.main()
