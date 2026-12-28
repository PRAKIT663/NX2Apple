"""tools/mk1 with made-up packages: no game data, no keys."""
from pathlib import Path
import io, json, os, plistlib, struct, sys, tempfile, unittest, zipfile
from contextlib import redirect_stdout

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import mk1, menu


def pfs0(*names):
    pool, rows = b'', b''
    for n in names: rows += struct.pack('<QQII', 0, 0, len(pool), 0); pool += n.encode() + b'\0'
    return b'PFS0' + struct.pack('<III', len(names), len(pool), 0) + rows + pool + b'\0' * 0x200


class Mk1(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = Path(t.name); os.environ['MK1_WORK'] = str(self.t); os.environ.pop('GITHUB_STEP_SUMMARY', None)
        o = redirect_stdout(io.StringIO()); self.out = o.__enter__(); self.addCleanup(o.__exit__, None, None, None)

    def file(self, name, *names): p = self.t / name; p.write_bytes(pfs0(*names)); return p

    def tik(self, i): return f'{mk1.AOC + i:016x}{"0" * 16}.tik'

    ID = '1' + 'aB_-' * 8

    def test_links(self):
        for u in (self.ID, f' {self.ID}\n', f'https://drive.google.com/file/d/{self.ID}/view?usp=drivesdk', f'https://drive.google.com/open?id={self.ID}', f'https://drive.google.com/uc?export=download&id={self.ID}', f'https://drive.usercontent.google.com/download?id={self.ID}&export=download'):
            self.assertEqual(mk1.link(u), ('drive', self.ID), u)
        self.assertEqual(mk1.link('https://store1.gofile.io/x/prod.keys', True)[0], 'direct')
        for u, keys in (('https://store1.gofile.io/x', False), ('http://gofile.io/x', True), ('https://gofile.io.evil.example/x', True), (f'https://drive.google.com.evil.example/file/d/{self.ID}', True), (f'https://drive.google.com/drive/folders/{self.ID}', True), ('https://drive.google.com/', True), ('hello', True), ('https://[x', True)):
            kind, why = mk1.link(u, keys); self.assertIsNone(kind, u); self.assertNotIn(u, why)

    def test_all_links_are_named_at_once_without_addresses(self):
        env = {'KEYS_URL': 'https://a.example/k', 'GAME_URL': '', 'UPDATE_URL': '', 'DLC_URL': 'https://b.example/d'}; os.environ.update(env); self.addCleanup(lambda: [os.environ.pop(k, None) for k in env])
        with self.assertRaises(SystemExit) as e: mk1.links()
        for w in ('Keys_URL', 'MK1_GAME_URL: empty', 'MK1_DLC_URL'): self.assertIn(w, str(e.exception))
        self.assertNotIn('MK1_UPDATE_URL', str(e.exception)); self.assertNotIn('example', str(e.exception) + self.out.getvalue())
        os.environ.update(KEYS_URL=self.ID, GAME_URL=self.ID, DLC_URL=''); mk1.links()

    def test_packages(self):
        a, b = self.file('a.nsp'), self.file('b.nsp')
        out, bad = mk1.sort_contents({a: [('Application', mk1.APP, 0)], b: [('Patch', mk1.UPDATE, 1900544), ('AddOnContent', mk1.AOC + 7, 0)]})
        self.assertEqual(bad, []); self.assertEqual([x[:2] for x in out['dlc']], [(7, 0)])
        base = {a: [('Application', mk1.APP, 0)]}
        for more, word in (({b: [('Application', 0x0100F2200C984000, 0)]}, 'not Mortal Kombat 1'), ({b: 'cannot be read'}, 'cannot be read'), ({b: [('Application', mk1.APP, 0)]}, 'exactly one')):
            self.assertIn(word, '; '.join(mk1.sort_contents(base | more)[1]))
        self.assertIn('exactly one', '; '.join(mk1.sort_contents({})[1]))

    def test_what_each_dlc_needs(self):
        t, one = {f'{mk1.AOC + 1:016x}'}, mk1.AOC + 1; g = 1900544
        self.assertEqual(mk1.dlc_problem(one, t, (mk1.APP, g), g), ''); self.assertEqual(mk1.dlc_problem(one, t, (mk1.APP, 0), g), '')
        for args, word in (((one, t, (mk1.APP, g + 65536), g), 'needs update 1.30.0 (v1966080), the files are 1.29.0'), ((one, set(), (mk1.APP, 0), g), 'no ticket'), ((one, t, None, g), 'could not be read'),
                           ((one, t, (0x0100F2200C984000, 0), g), 'another game'), ((mk1.AOC + 2001, t, (mk1.APP, 0), g), 'not a DLC'), ((mk1.AOC, t, (mk1.APP, 0), g), 'not a DLC')):
            self.assertIn(word, mk1.dlc_problem(*args))

    def zip(self, name, files):
        with zipfile.ZipFile(self.t / name, 'w') as z:
            for n, b in files.items(): z.writestr(n, b)
        return (self.t / name).read_bytes()

    def test_unpack(self):
        (self.t / 'base.download').write_bytes(pfs0('x.ncz')); (self.t / 'update.download').write_bytes(pfs0('x.nca'))
        inner = self.zip('inner', {'four.nsp': pfs0('d')})
        self.zip('dlc.download', {'a/one.nsp': pfs0('a'), 'two.nsz': pfs0('b.ncz'), '../../three.nsp': pfs0('c'), 'more.zip': inner, 'readme.txt': b'x', 'bad.nsp': b'<html>' * 99}); mk1.unpack()
        self.assertEqual(sorted(p.name for p in (self.t / 'games').iterdir()), ['base-0.nsz', 'update-0.nsp'])   # DLC never goes where the packer looks
        self.assertEqual(sorted(p.suffix for p in (self.t / 'dlc-in').iterdir()), ['.nsp', '.nsp', '.nsp', '.nsz']); self.assertIn('bad.nsp: not a Switch package', self.out.getvalue())
        self.assertFalse((self.t.parent / 'three.nsp').exists()); self.assertFalse(list(self.t.glob('unpacked-*')))

    def test_a_bad_dlc_download_does_not_stop_the_game(self):
        (self.t / 'dlc.download').write_bytes(b'PK\x03\x04' + b'x' * 500); mk1.unpack(); self.assertIn('built without it', self.out.getvalue())
        (self.t / 'update.download').write_bytes(b'<html>quota</html>' * 50)
        with self.assertRaisesRegex(SystemExit, 'not a Switch package'): mk1.unpack()

    def test_7z_goes_to_unar(self):
        tool = self.t / 'bin'; tool.mkdir(); (tool / 'unar').write_text('#!/usr/bin/env python3\nimport sys,pathlib\npathlib.Path(sys.argv[3], "x.nsp").write_bytes(b"PFS0" + bytes(600))\n'); (tool / 'unar').chmod(0o755)
        old = os.environ['PATH']; os.environ['PATH'] = f'{tool}:{old}'; self.addCleanup(os.environ.__setitem__, 'PATH', old)
        (self.t / 'dlc.download').write_bytes(b'7z\xbc\xaf\x27\x1c' + bytes(50)); mk1.unpack(); self.assertEqual([p.name for p in (self.t / 'dlc-in').iterdir()], ['dlc-0.nsp'])

    def test_convert(self):
        class Prog: close = staticmethod(lambda ok: None)
        class Fake:
            BuildError, PROG = ValueError, Prog; tool_env = staticmethod(dict)
            @staticmethod
            def decompress_nsz(folder, app, fam, keys, env, tmp):
                if 'bad' in fam['base'].name: raise ValueError(f'nsz exit code 1 in {tmp}')
                tmp.mkdir(); out = tmp / (fam['base'].stem + '.nsp'); out.write_bytes(b'x' * 9); return {'base': out}
        old = mk1.packer; mk1.packer = lambda: Fake; self.addCleanup(setattr, mk1, 'packer', old)
        for n in ('games/base-0.nsz', 'games/update-0.nsp', 'dlc-in/dlc-0.nsz', 'dlc-in/bad.nsz'): (self.t / n).parent.mkdir(exist_ok=True); (self.t / n).write_bytes(b'z')
        mk1.convert(); self.assertEqual(sorted(p.name for p in self.t.glob('*/*')), ['base-0.nsp', 'dlc-0.nsp', 'update-0.nsp']); self.assertIn('bad.nsz could not be converted', self.out.getvalue()); self.assertNotIn(str(self.t), self.out.getvalue())
        (self.t / 'games/bad.nsz').write_bytes(b'z')
        with self.assertRaisesRegex(SystemExit, 'bad.nsz could not be converted'): mk1.convert()

    def test_host_functions_a_game_asks_for(self):
        s = [('_ZN2nn3aoc17CountAddOnContentEv', False, 0), ('_ZN2nn3aoc3NewEv', False, 0), ('_ZN2nn2fs8OpenFileEv', False, 0), ('_ZN2nn3aoc4MineEv', True, 0)]
        self.assertEqual(mk1.aoc_functions(s, {'_ZN2nn3aoc17CountAddOnContentEv'}), [('_ZN2nn3aoc17CountAddOnContentEv', True), ('_ZN2nn3aoc3NewEv', False)])

    FRESH = [['title_id', '01006560184E6000'], ['build', 'v1900544', '1.29.0', 'main=ab', 'sdk=cd'], ['package', 'v1900544'], ['modules', 'main sdk'], ['romfs_marker', 'x']]

    def test_profile(self):
        good = [list(r) for r in self.FRESH]; self.assertEqual(mk1.profile_problems(good, self.FRESH), [])
        draft = mk1.read_profile(Path(mk1.__file__).parent / 'profile/game.tsv.draft'); self.assertIn('TODO', '; '.join(mk1.profile_problems(draft, self.FRESH)))
        for row, col, value, word in ((1, 3, 'main=00', 'build ID of main'), (0, 1, '0100F2200C984000', 'another game'), (2, 1, 'v0', 'package'), (1, 1, 'v0', 'no build row')):
            r = [list(x) for x in good]; r[row][col] = value; self.assertIn(word, '; '.join(mk1.profile_problems(r, self.FRESH)))
        with self.assertRaisesRegex(SystemExit, 'not in the repository'): mk1.profile(self.t / 'game.tsv')

    def test_mask(self):
        s = mk1.masked(f'key {"a1" * 16} at https://drive.google.com/x?id=1 in {self.t}/games'); self.assertEqual(s, 'key <hex> at <url> in <work>/games')

    def ipa(self, **files):
        p = self.t / 'x.ipa'; base = {'Info.plist': plistlib.dumps({'DMTitleID': '01006560184E6000', 'CFBundleShortVersionString': '1.29.0'}), 'romfs.id': b'DMROMFSID1', 'dm/dlc.txt': b'x', 'msl/a': b'x'}
        with zipfile.ZipFile(p, 'w') as z:
            for n, b in (base | {k.replace('__', '/').replace('_dot_', '.'): v for k, v in files.items()}).items():
                if b is not None: z.writestr('Payload/G.app/' + n, b)
        return p

    def test_verify(self):
        img = struct.pack('<8sQQQ', b'DMROMFS1', 32, 8, 1) + bytes(8); want = lambda *i: (self.t / 'dlc.json').write_text(json.dumps({'found': 3, 'ready': list(i)}))
        mk1.verify(self.ipa()); want(1); mk1.verify(self.ipa(aoc__1_dot_img=img)); self.assertIn('DLC found: 3, DLC in the IPA: 1', self.out.getvalue())
        for ready, files, word in (((), {'romfs_dot_img': b'x'}, 'Game files'), ((), {'a_dot_tik': b'x'}, 'Game files'), ((), {'aoc__1_dot_img': img}, 'expected'), ((1,), {}, 'expected'), ((1, 2), {'aoc__1_dot_img': img}, 'expected'),
                                   ((1,), {'aoc__1_dot_img': img[:-1]}, 'not whole'), ((), {'dm__dlc_dot_txt': None}, 'DLC folder'), ((), {'msl__a': None}, 'shader')):
            want(*ready)
            with self.assertRaisesRegex(SystemExit, word): mk1.verify(self.ipa(**files))

    def test_space(self):
        mk1.space(0)
        with self.assertRaisesRegex(SystemExit, 'needs'): mk1.space(10**9)


if __name__ == '__main__': unittest.main()
