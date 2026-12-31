"""tools/mk1 with made-up packages: no game data, no keys."""
from pathlib import Path
import http.server, io, json, os, plistlib, re, struct, subprocess, sys, threading, types, tempfile, unittest, zipfile
from contextlib import redirect_stdout

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); import alloc, app, fetch, watch, mk1, menu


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

    def test_verify_activation(self):
        info = plistlib.dumps({'DMTitleID': '01006560184E6000', 'CFBundleShortVersionString': '1.29.0', 'CFBundleExecutable': 'G'}); good = b'..MK1Activation..mortal-kombat-1..MortalKombat1/activation/v1..'
        p = self.ipa(**{'Info_dot_plist': info, 'G': good}); mk1.verify(p, True)
        with self.assertRaisesRegex(SystemExit, 'gate is not in'): mk1.verify(self.ipa(**{'Info_dot_plist': info, 'G': b'x'}), True)

    ROWS = 'DM_FPS_TARGET\tchoice\t30=30 fps,60=60 fps\tDM_GAME_FPS_TARGET\tDM_GAME_FPS_TARGET!=0\tGame\tRate\t\tlevel=basic\nDM_FPS\tchoice\t0=A,30=30,60=60\t0\tplatform:ios&gfxapi:nvn\tGame\tCap\tnote\tlevel=basic\nDM_NARUTO_OUTPUT\tchoice\t0=A,480=480p,540=540p,720=720p,-1=S\t0\tplatform:ios\tGame\tOut\tnote\tlevel=basic\n'

    def test_rows(self):
        t = self.t / 'settings.tsv'
        for (res, fps), (out, target) in {('auto', '30'): ('0', '30'), ('1080', '60'): ('1080', '60'), ('native', 'auto'): ('-1', 'DM_GAME_FPS_TARGET')}.items():
            t.write_text(self.ROWS, encoding='utf-8'); menu.rows(t, res, fps); r = {l.split('\t')[0]: l.split('\t') for l in t.read_text(encoding='utf-8').splitlines()}
            self.assertEqual((r['DM_NARUTO_OUTPUT'][3], r['DM_FPS_TARGET'][3]), (out, target)); self.assertEqual([o.split('=')[0] for o in r['DM_NARUTO_OUTPUT'][2].split(',')], ['0', '480', '540', '720', '1080', '-1'])
            self.assertEqual(r['DM_FPS'][3], '0'); self.assertTrue(r['DM_FPS'][4].endswith('&DM_GAME_FPS_TARGET==0'))   # one row a game, and the one that can slow it never starts at 30
            self.assertTrue(all(len(x) == 9 for x in r.values()))
        for bad in (('999', '30'), ('auto', '45')):
            t.write_text(self.ROWS, encoding='utf-8')
            with self.assertRaises(SystemExit): menu.rows(t, *bad)

    def test_lines_by_phone(self):
        src = Path(app.__file__).read_text(encoding='utf-8'); f = src[src.index('static int mk1_lines_for'):src.index('static int mk1_lines(void)')]
        (self.t / 'l.c').write_text('#include <stdio.h>\n' + f + 'int main(int c, char **v) { for (int i = 1; i < c; i++) printf("%d ", mk1_lines_for(v[i])); }')
        subprocess.run([os.environ.get('CC', 'cc'), str(self.t / 'l.c'), '-o', str(self.t / 'l')], check=True)
        phones = {'iPhone14,5': 480, 'iPhone14,4': 480, 'iPhone14,2': 480, 'iPhone14,7': 480, 'iPhone15,2': 480, 'iPhone15,4': 480, 'iPhone15,5': 480, 'iPhone16,1': 540, 'iPhone16,2': 540, 'iPhone17,3': 540, 'iPhone18,1': 540, 'iPad13,16': 540}
        self.assertEqual(subprocess.run([str(self.t / 'l'), *phones], capture_output=True, text=True).stdout.split(), [str(x) for x in phones.values()])

    def test_patches_stop_at_another_source(self):
        p = self.t / 'x.m'; p.write_text('a a b'); s = app.Source(p); s.swap('b', 'c'); s.swap('a', 'd', 2); s.save(); self.assertEqual(p.read_text(), 'd d c')
        with self.assertRaisesRegex(SystemExit, 'expected 1 of'): s.swap('zz', '')

    def test_gate_talks_to_the_same_service(self):
        h = (Path(mk1.__file__).parent / 'MK1Activation.h').read_text(encoding='utf-8')
        for w in ('https://dragon-ball-activation.fcprakit02443.workers.dev', 'code.length != 36', 'kSecAttrAccessibleWhenUnlockedThisDeviceOnly', '@"redeem" : @"check"'): self.assertIn(w, h)
        self.assertRegex('mortal-kombat-1', r'^[a-z0-9-]{1,64}$'); self.assertNotRegex(h, r'\b[0-9a-f]{36}\b')   # the service's rule for a game's name; and no code in the source

    def frame_rate(self, found, fixed):
        seg = [(0, 0)] * 3; mods = {'nso': types.SimpleNamespace(read=lambda p: types.SimpleNamespace(image=b'', text_end=0, segments=seg)), 'ue_cvar': types.SimpleNamespace(find_all=lambda *a: (found, [])), 'ue_fixed_rate': types.SimpleNamespace(find=lambda *a: fixed)}
        old = {k: sys.modules.get(k) for k in mods}; sys.modules.update(mods)
        try: return mk1.frame_rate('main')
        finally:
            for k, v in old.items(): sys.modules.pop(k) if v is None else sys.modules.__setitem__(k, v)

    def test_reviewed_profile(self):
        rows = mk1.read_profile(Path(mk1.__file__).parent / 'profile/game.tsv'); self.assertEqual(mk1.profile_problems(rows, rows), [])
        other = [[c.replace('main=6', 'main=7') for c in r] for r in rows]; self.assertTrue(any('build ID of main' in b for b in mk1.profile_problems(rows, other)))

    def serve(self, data, ranges=True, cut=0, refuse=0):
        cuts, no = [cut], [refuse]
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if not ranges: self.send_response(200); self.send_header('Content-Length', str(len(data))); self.end_headers(); return
                if no[0] and self.headers['Range'] != 'bytes=0-0': no[0] -= 1; self.send_response(429); self.send_header('Content-Length', '0'); self.end_headers(); return
                a, b = map(int, self.headers['Range'][6:].split('-')); part = data[a:b + 1]
                self.send_response(206); self.send_header('Content-Range', f'bytes {a}-{a + len(part) - 1}/{len(data)}'); self.send_header('Content-Length', str(len(part))); self.end_headers()
                if cuts[0] and len(part) > 1: cuts[0] -= 1; part = part[:len(part) // 2]   # a connection lost half way
                self.wfile.write(part)
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        return f'http://127.0.0.1:{s.server_port}/secret-name'

    def test_fetch(self):
        data = os.urandom(3_000_001); out = self.t / 'f'; quiet = dict(piece=400_000, wait=0, say=lambda *a, **k: None)
        for cut in (0, 5): self.assertEqual(fetch.fetch(self.serve(data, cut=cut), out, **quiet), len(data)); self.assertEqual(out.read_bytes(), data)
        with self.assertRaises(fetch.Whole): fetch.fetch(self.serve(data, ranges=False), out)

    def test_fetch_refused(self):
        data, said = os.urandom(3_000_001), []; out = self.t / 'f'; say = lambda *a, **k: said.append(a[0])
        fetch.fetch(self.serve(data, refuse=4), out, piece=400_000, wait=0.01, say=say); self.assertEqual(out.read_bytes(), data)   # refused, then served: what arrived is kept
        self.assertTrue(any('HTTP 429' in x for x in said)); self.assertTrue(any('going on with 2 connection' in x for x in said))
        with self.assertRaises(OSError) as e: fetch.fetch(self.serve(data, refuse=10**6), out, piece=400_000, wait=0.01, patience=0.1, say=say)
        self.assertIn('HTTP 429', str(e.exception)); self.assertNotIn('secret-name', str(e.exception) + ''.join(said))

    def test_workflow_values_stay_text(self):
        text = (Path(mk1.__file__).parents[2] / '.github/workflows/build-mortal-kombat-1.yml').read_text(encoding='utf-8')
        for k, v in re.findall(r'^ +([A-Z][A-Z0-9_]+): +([^#\n]+?) *(?:#.*)?$', text, re.M):   # GitHub reads 0100...E6000 as a number, and that number is Infinity
            self.assertFalse(re.fullmatch(r'[-+]?(\d[\d.]*([eE][-+]?\d+)?|0x[0-9a-fA-F]+)', v), f'{k} needs quotes')

    def watched(self, code, **now):
        said = []; s = dict(disk=50, swap=0, level=1, top='x') | now
        r = watch.run([sys.executable, '-u', '-c', code], self.t / 'log', self.t, say=lambda x, **k: said.append(x), look=lambda f: s, every=0.2, tell=0.2, grace=2, mask=lambda x: x.replace('secret', '<x>'))
        return r, '\n'.join(said)

    def test_watch(self):
        (code, why), said = self.watched("import time; print('step secret'); time.sleep(0.6); print('end'); raise SystemExit(3)"); self.assertEqual((code, why), (3, None))
        self.assertIn('step <x>', said); self.assertNotIn('secret', said); self.assertIn('end', said); self.assertIn('[machine] disk 50 GB', said)
        for now, word in (({'disk': 1}, 'disk is almost full'), ({'swap': 20}, 'memory ran out')):
            (code, why), said = self.watched("import subprocess, sys, time; print('shaders'); subprocess.run(['sleep', '60'])", **now)
            self.assertNotEqual(code, 0); self.assertIn(word, why); self.assertIn('last line: shaders', why)
        ok = dict(disk=50, swap=1, level=4, top=''); self.assertIsNone(watch.trouble(ok, 60, 100)); self.assertIn('critical', watch.trouble(ok, 200, 100)); self.assertIn('time', watch.trouble(ok, 0, -1))
        self.assertGreater(watch.sample(self.t)['disk'], 0)

    def test_keep_and_load_shaders(self):
        import sqlite3
        sys.path.insert(0, str(Path(mk1.__file__).parents[2]))
        try: import pyzipper
        except ImportError: self.skipTest('pyzipper is not installed')
        os.environ.update(MK1_WORK=str(self.t), ARTIFACT_PASSWORD='a test password 123', GITHUB_OUTPUT=str(self.t / 'out')); (self.t / 'games').mkdir(exist_ok=True); d = mk1.shader_dir(); d.mkdir(parents=True)
        db = sqlite3.connect(d / 'cas-abc.db'); db.execute('PRAGMA journal_mode=WAL'); db.execute('create table t(x)'); db.execute('insert into t values (?)', (os.urandom(3 << 20),)); db.commit()
        mk1.keep_shaders(); db.close(); self.assertIn('keep=true', (self.t / 'out').read_text())
        import shutil; shutil.rmtree(d); os.environ['ARTIFACT_PASSWORD'] = 'a test password 123'; mk1.load_shaders()
        self.assertEqual(sqlite3.connect(d / 'cas-abc.db').execute('select length(x) from t').fetchone()[0], 3 << 20); self.assertFalse((self.t / 'shader-cache/shaders.zip').exists())

    def test_several_dlc_links(self):
        a, b = 'https://s1.gofile.io/download/direct/a/one.nsp', 'https://s2.gofile.io/download/direct/b/My DLC two.7z'; self.addCleanup(os.environ.pop, 'DLC_URL', None)
        for text in (f'{a}\n{b}\n', f'{a}\r\n\r\n {b}', f'{a} {b}', f'{a}, {b}', f'{a}\n{b}\n{a}'): os.environ['DLC_URL'] = text; self.assertEqual(mk1.addresses('DLC_URL'), [a, b], repr(text))
        (self.t / 'dlc.download').write_bytes(pfs0('a')); self.zip('2-dlc.download', {'x.nsp': pfs0('b'), 'y.nsp': pfs0('c')}); mk1.unpack()
        self.assertEqual(len(list((self.t / 'dlc-in').iterdir())), 3)

    def test_packages_go_when_the_shaders_start(self):
        os.environ['MK1_WORK'] = str(self.t); g = self.t / 'games'; g.mkdir(exist_ok=True); (g / 'update-0.nsp').write_bytes(b'x'); real = watch.run
        def fake(cmd, log, folder, line=None, **k):
            line('[1] [7/10] shader split'); self.assertTrue((g / 'update-0.nsp').exists()); line('[1] [8/10] iOS shaders ...'); return 0, None
        watch.run = fake; self.addCleanup(setattr, watch, 'run', real)
        with self.assertRaises(SystemExit) as e: mk1.build()
        self.assertEqual(e.exception.code, 0); self.assertFalse((g / 'update-0.nsp').exists())

    def test_program_list_is_read_before_the_packages_go(self):
        os.environ['MK1_WORK'] = str(self.t); (self.t / 'games').mkdir(exist_ok=True); pack = self.t / 'games/base-0.nsp'; pack.write_bytes(b'x'); got = []
        m = types.SimpleNamespace(extract=lambda *a, **k: 'dir', list_nsp_programs=lambda nx, keys, b, u, app, log, env: {1: b.read_bytes()}, discover_sibling_programs=lambda *a: 1 / 0)
        def cli(args):
            self.assertEqual(m.extract('nx', 'keys', 'ex', 'v1', pack, None, self.t, 5, 'repo'), 'dir'); pack.unlink(); got.append(m.discover_sibling_programs({}, 5, pack, None, 'nx', 'keys', 'log', {})); return 0
        m.cli = cli; old = mk1.packer; mk1.packer = lambda: m; self.addCleanup(setattr, mk1, 'packer', old); keys = mk1.keys; mk1.keys = lambda: self.t / 'prod.keys'; self.addCleanup(setattr, mk1, 'keys', keys)
        with self.assertRaises(SystemExit) as e: mk1.pack()
        self.assertEqual(e.exception.code, 0); self.assertEqual(got, [{1: b'x'}])

    def test_link_with_spaces(self):
        self.assertEqual(mk1.link('https://s1.gofile.io/download/direct/ab/My DLC [1].nsp'), ('direct', 'https://s1.gofile.io/download/direct/ab/My%20DLC%20[1].nsp'))
        self.assertEqual(mk1.link('https://s1.gofile.io/download/direct/ab/a%20b.nsp')[1], 'https://s1.gofile.io/download/direct/ab/a%20b.nsp')
        for bad in ('https://s1.gofile.io/download/direct/a/b https://s1.gofile.io/download/direct/a/c', 'https://s1.gofile.io/download/direct/a/b\nx'): self.assertIn('more than one', mk1.link(bad)[1])

    def test_frame_rate(self):
        none = (None, None, None, 'no UEngine::FixedFrameRate')
        for found, fixed in (({'t.MaxFPS': 0}, none), ({}, (1, 2, 3, 'x'))): self.assertIn('fps_target\t60', self.frame_rate(found, fixed)[0])
        lines, text = self.frame_rate({}, none); self.assertEqual(lines, []); self.assertIn('Automatic', text)

    def allocator_image(self):
        """A main with the allocator: its name at 0x8100, its table at 0xa110 (the getter in slot 21, which no layout has), its constructor at 0x1300, called at 0x2004"""
        img = bytearray(0xc000); put = lambda a, *w: struct.pack_into('<' + 'I' * len(w), img, a, *w)
        adrp = lambda d, a, t: 0x90000000 | ((t >> 12) - (a >> 12) & 3) << 29 | ((t >> 12) - (a >> 12) >> 2 & 0x7FFFF) << 5 | d
        img[0x8100:0x8110] = 'Binned3\0'.encode('utf-16-le'); put(0x1000, adrp(0, 0x1000, 0x8100), 0x91000000 | 0x100 << 10, 0xD65F03C0); put(0x1500, 0xD65F03C0); put(0x1600, 0x52800020, 0xD65F03C0)
        put(0x1300, adrp(8, 0x1300, 0xa110), 0x91000000 | 0x110 << 10 | 8 << 5 | 8, 0xF9000008, 0xD2A80001, 0xF2C00121, 0xD65F03C0); put(0x2004, 0x94000000 | (0x1300 - 0x2004 >> 2) & 0x3FFFFFF)
        slots = [0x1500] * 21 + [0x1000, 0x1600, 0x1500]; return bytes(img), {0xa110 + 8 * i: f for i, f in enumerate(slots)}

    def test_allocator_report(self):
        img, rel = self.allocator_image(); text = '\n'.join(alloc.describe(alloc.Main(img, 0x8000, 0x8000, 0xa000, rel)))
        for part in ("name 'Binned3' (utf-16-le) at 0x8100; code that gives it: 0x1000", '37 GB made at 0x1310, in the function at 0x1300, called at: 0x2004', 'table at 0xa110, 24 functions', '21 0x1000 code, first return after 2 instructions  <- name',
                     '22 0x1600 returns 1', 'its address is made at 0x1304, in 0x1300, called at: 0x2004'): self.assertIn(part, text)
        self.assertEqual(alloc.describe(alloc.Main(bytes(0xc000), 0x8000, 0x8000, 0xa000, {})), [])

    def test_what_a_function_does(self):
        code = [(0x1300, 'ldr', 'x8, [x0]'), (0x1304, 'mov', 'x19, x2'), (0x1308, 'ldr', 'x8, [x8, #0x18]'), (0x130c, 'mov', 'w20, w3'), (0x1310, 'str', 'x1, [x19]'), (0x1314, 'blr', 'x8'), (0x1318, 'bl', '#0x1500'), (0x131c, 'mov', 'w0, #1'), (0x1320, 'ret', '')]
        real = alloc.disassemble; self.addCleanup(setattr, alloc, 'disassemble', real); alloc.disassemble = lambda img, a, end: [x for x in code if a <= x[0] < end]
        text = alloc.facts(alloc.Main(bytes(0x2000), 0x2000, 0x2000, 0x2000, {}), 0x1300, [0x1400, 0x1500], lambda t: None)
        self.assertIn('reads x0, x1, x2, w3; stores 64 at [x2]; calls slot 3, calls slot 1; returns w0 = #1', text)

    def test_direct_calls_are_counted(self):
        img, rel = self.allocator_image(); img = bytearray(img); rel[0xa110 + 8 * 5] = 0x1700; struct.pack_into('<I', img, 0x1700, 0xD65F03C0)
        for a in (0x3000, 0x3004, 0x1504): struct.pack_into('<I', img, a, 0x94000000 | (0x1700 - a >> 2) & 0x3FFFFFF)   # two from elsewhere, one from a function of the table
        n = alloc.direct(alloc.Main(bytes(img), 0x8000, 0x8000, 0xa000, rel), 0xa110); self.assertEqual((n[5], sorted(n)), (2, list(range(3, 12))))

    def test_a_build_stops_without_the_allocator(self):
        (self.t / 'main.nso').write_bytes(b'x'); real = alloc.report; self.addCleanup(setattr, alloc, 'report', real); self.addCleanup(os.environ.pop, 'MODE', None)
        for ok, mode, stops in ((True, 'build', False), (False, 'build', True), (None, 'build', True), (False, 'check', False)):
            alloc.report = lambda p, ok=ok: (ok, 'why'); os.environ['MODE'] = mode
            if stops:
                with self.assertRaisesRegex(SystemExit, 'would not start'): mk1.allocator()
            else: mk1.allocator()
            self.assertIn('why', (self.t / 'check/allocator.md').read_text())

    def test_space(self):
        mk1.space(0)
        with self.assertRaisesRegex(SystemExit, 'needs'): mk1.space(10**9)


if __name__ == '__main__': unittest.main()
