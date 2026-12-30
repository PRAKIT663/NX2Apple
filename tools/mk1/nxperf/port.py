#!/usr/bin/env python3
"""Adds NxPerf to an IPA built with NxNative.

  python3 port.py game.ipa --check                     what this game can take, nothing written
  python3 port.py game.ipa game-smooth.ipa [--seed pso_user.tsv ...]

Everything is looked up in the IPA itself (the app's symbols, the game's console variables), so no address is kept here.
What is not found is left out and named; the rest still works. The IPA has to be signed again, as any changed one.
"""
import argparse, copy, json, os, shutil, struct, sys, zipfile
from array import array
HERE = os.path.dirname(os.path.abspath(__file__))
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]
PROF = b'NXPERF PROFILE1\0'
FIELDS = 'nmod mods prep mod_base mod_stride fps_target presents screen pool aa taaw mbq bloom mid max'.split()
SYMS = dict(nmod='_g_nmod', mods='_g_mod', prep='_dm_guest_write_prepare', fps_target='_dm_fps_lock_tick.target', presents='_g_present_n')
# Unreal's name, and the default that tells the variable itself from the places that only look it up
F = lambda v: lambda d, f: f is not None and abs(f - v) < 1e-6
CVARS = dict(screen=('r.ScreenPercentage', F(100)), pool=('r.Streaming.PoolSize', lambda d, f: d == 0xffffffff or (d or 0) >= 64 and d <= 65536),
             aa=('r.AntiAliasingMethod', lambda d, f: d in (2, 4)), taaw=('r.TemporalAACurrentFrameWeight', F(.04)), mbq=('r.MotionBlurQuality', lambda d, f: d == 4),
             bloom=('r.BloomQuality', lambda d, f: d == 5), mid=('r.Color.Mid', F(.5)), max=('r.Color.Max', F(1)))
HEAP = {b'_malloc_create_zone': b'_dbp_create', b'_malloc_good_size': b'_dbp_good', b'_malloc_size': b'_dbp_size', b'_malloc_zone_free': b'_dbp_free',
        b'_malloc_zone_malloc': b'_dbp_malloc', b'_malloc_zone_memalign': b'_dbp_memalign', b'_malloc_zone_realloc': b'_dbp_realloc'}
SOUND = {b'_AudioUnitSetProperty': b'_dbp_au_set'}


class App:
    def __init__(s, b):
        s.b = b; s.sec = {}; s.sym = {}; s.dylibs = 0; s.uuid = None; s.cf = None; s.enc = False
        if u32(b, 0) != 0xfeedfacf: sys.exit('the app is not a plain arm64 Mach-O')
        s.ncmds, s.cmdsize = u32(b, 16), u32(b, 20); o = 32; s.first = len(b)
        for _ in range(s.ncmds):
            c, n = u32(b, o), u32(b, o + 4)
            if c == 0x19:
                va, _, fo, fs = struct.unpack_from('<QQQQ', b, o + 24); seg = bytes(b[o + 8:o + 24]).rstrip(b'\0').decode()
                if seg == '__TEXT': s.base = va
                for k in range(u32(b, o + 64)):
                    p = o + 72 + 80 * k; name = bytes(b[p:p + 16]).rstrip(b'\0').decode(); a, z, f = struct.unpack_from('<QQI', b, p + 32)
                    s.sec[seg, name] = (a, z, f)
                    if f and seg == '__TEXT': s.first = min(s.first, f)
            elif c & 0x7fffffff in (0xc, 0x18, 0x1f): s.dylibs += 1; s.names = getattr(s, 'names', []) + [bytes(b[o + u32(b, o + 8):o + n]).split(b'\0')[0]]
            elif c == 0x1b: s.uuid = bytes(b[o + 8:o + 24])
            elif c == 0x80000034: s.cf = u32(b, o + 8)
            elif c == 0x2c and u32(b, o + 16): s.enc = True
            elif c == 2:
                so, ns, st = u32(b, o + 8), u32(b, o + 12), u32(b, o + 16); want = {v.encode() for v in SYMS.values()} | {b'_dm_fps_lock_tick', b'_au_render'}
                for i in range(ns):
                    x, ty, _, _, v = struct.unpack_from('<IBBHQ', b, so + 16 * i)
                    if ty & 0xe == 0xe and not ty & 0xe0:
                        e = b.find(b'\0', st + x); nm = bytes(b[st + x:e])
                        if nm in want: s.sym[nm.decode()] = v
            o += n

    def code(s, name, n):
        a, _, f = s.sec['__TEXT', '__text']; o = s.sym[name] - a + f
        return o, [u32(s.b, o + 4 * i) for i in range(n)]


def cvars(app):
    """Unreal registers a variable as: x1 = name (UTF-16), w2 / s0 = default, call; then the object's address for its destructor."""
    t, w = app.sec.get(('__TEXT', '__dmmainx0')), app.sec.get(('__DMmainW', '__img'))
    if not t or not w: return {}, 'the game code is not laid out as expected'
    RO = t[1]; ro = bytes(app.b[w[2]:w[2] + w[1]]); at = {}
    for k, (n, _) in CVARS.items():
        q = ('\0' + n + '\0').encode('utf-16le'); i = ro.find(q)
        while i >= 0:
            if not i & 1: at[RO + i + 2] = k
            i = ro.find(q, i + 2)
    if not at: return {}, 'not an Unreal game (its console variables are not there)'
    W = array('I'); W.frombytes(bytes(app.b[t[2]:t[2] + t[1]])); pages = {a >> 12 for a in at}; refs = set()
    for i, x in enumerate(W):
        if x & 0x9f000000 == 0x90000000:
            im = (x >> 5 & 0x7ffff) << 2 | x >> 29 & 3; im -= (im & 1 << 20) << 1; p = (i >> 10) + im
            if p in pages:
                r = x & 31
                for j in range(i + 1, min(i + 40, len(W))):
                    y = W[j]
                    if y & 0xffc00000 == 0x91000000 and y >> 5 & 31 == r and (p << 12) + (y >> 10 & 0xfff) in at: refs.add(j); break
    found = {}
    for j in sorted(refs):
        R, S, last = {}, {}, None
        for i in range(max(0, j - 60), min(len(W), j + 40)):
            x = W[i]; d = x & 31; n = x >> 5 & 31
            if x & 0x9f000000 == 0x90000000:
                im = (x >> 5 & 0x7ffff) << 2 | x >> 29 & 3; im -= (im & 1 << 20) << 1; R[d] = (i >> 10) + im << 12
            elif x & 0xffc00000 == 0x91000000:
                R[d] = R[n] + (x >> 10 & 0xfff) if R.get(n) is not None else None
                if last and R[d] and R[d] >= RO and i - last[1] < 9: found.setdefault(last[0], []).append((R[d], last[2], last[3])); last = None
            elif x & 0xffe0ffe0 == 0xaa0003e0: R[d] = R.get(x >> 16 & 31)
            elif x & 0x7f800000 == 0x52800000: R[d] = (x >> 5 & 0xffff) << 16 * (x >> 21 & 3)
            elif x & 0x7f800000 == 0x12800000: R[d] = ~((x >> 5 & 0xffff) << 16 * (x >> 21 & 3)) & 0xffffffff
            elif x & 0x7f800000 == 0x72800000:
                h = 16 * (x >> 21 & 3)
                if R.get(d) is not None: R[d] = R[d] & ~(0xffff << h) | (x >> 5 & 0xffff) << h
            elif x & 0x7fe0ffe0 == 0x2a0003e0: R[d] = 0 if x >> 16 & 31 == 31 else R.get(x >> 16 & 31)
            elif x & 0xfffffc00 == 0x1e270000:
                v = 0 if n == 31 else R.get(n); S[d] = struct.unpack('<f', struct.pack('<I', v & 0xffffffff))[0] if v is not None else None
            elif x & 0xffe01fe0 == 0x1e201000:
                m = x >> 13 & 0xff; S[d] = (-1 if m >> 7 else 1) * (1 + (m & 15) / 16) * 2.0 ** ((m >> 4 & 3) + (1 if not m >> 6 & 1 else -3))
            elif x & 0xfffffc1f == 0xd63f0000:
                k = at.get(R.get(1)); last = (k, i, R.get(2), S.get(0)) if k else None
                for q in range(18): R[q] = None
                S = {}
    out = {}
    for k, c in found.items():
        ok = {a for a, d, f in c if CVARS[k][1](d, f)}
        if len(ok) == 1: out[k] = ok.pop()   # two that fit: better none than the wrong one
    return out, ''


def study(app):
    p, no = {}, []
    for k, n in SYMS.items():
        if n in app.sym: p[k] = app.sym[n] - app.base
    if '_dm_fps_lock_tick' in app.sym and 'mods' in p:
        w = app.code('_dm_fps_lock_tick', 120)[1]
        for i, x in enumerate(w[:-1]):   # mov w?, #size of a module's record; madd
            if x & 0xffe00000 == 0x52800000 and w[i + 1] & 0xffff8000 == 0x9b000000 | (x & 31) << 16:
                p['mod_stride'] = x >> 5 & 0xffff; p['mod_base'] = 0x18; break
    core = all(k in p for k in ('nmod', 'mods', 'prep', 'mod_stride'))
    if not core: no.append(('all options that act inside the game', "the app's symbols are not in this IPA, or its build differs too much"))
    cv, why = cvars(app) if core else ({}, '')
    if why: no.append(('3D size, textures, ghosting, bloom, darker, heap in a file', why))
    elif core:
        for k in CVARS:
            if k not in cv: no.append((CVARS[k][0], 'not found, its option is left out'))
    p.update(cv); has = set()
    if 'screen' in cv: has.add('3D')
    if 'pool' in cv: has.add('TEX_POOL')
    if 'mbq' in cv or 'taaw' in cv: has.add('GHOST')
    if 'bloom' in cv: has.add('BLOOM')
    if 'mid' in cv and 'max' in cv: has.add('LIGHT')
    if core and 'fps_target' in p and 'presents' in p: has.add('COOL')
    else: no.append(('steady 30 when too hot', "the app's frame lock is not in this build"))
    if cv: has.add('HEAP')
    snd = None
    if '_au_render' in app.sym:
        o, w = app.code('_au_render', 512); hit = [i for i, x in enumerate(w) if x & 0xfffffc00 in (0x934ffc00,)]
        if len(hit) == 2 and hit[1] - hit[0] == 5 and w[hit[0]] & 0x3ff == w[hit[0]] >> 5 & 31 | (w[hit[0]] & 31) << 5: snd = [o + 4 * i for i in hit]
    if snd: has.add('SOUND')
    else: no.append(('speaker limiter', "the app's six to two channel sum is another one"))
    return p, has, snd, no


def rows(has, old):
    C = lambda env, label, note, d, *o: dict(env='DM_PF_' + env, kind='choice', section='Game', label=label, note=note + ' มีผลเมื่อเริ่มเกมใหม่', default=d, level='basic', options=[list(x) for x in o])
    all_ = [
        ('3D', C('3D', 'ความละเอียดในเกม (ฉาก 3D)', 'ลดขนาดที่เกมวาดฉากจริงให้การ์ดจอเบาลง ตัวหนังสือยังคมเท่าเดิม อัตโนมัติใช้ 85% ส่วนเครื่องแรม 4 GB ใช้ 75%', 'auto', ('auto', 'อัตโนมัติ (สมดุล)'), ('100', '100% (ค่าเดิมของเกม)'), ('85', '85%'), ('75', '75%'), ('67', '67%'), ('50', '50% (เบาที่สุด)'))),
        ('COOL', C('COOL', 'รักษาความนิ่งตอนเครื่องร้อน', 'ใช้กับโหมด 60 fps ถ้าเครื่องร้อนจนทำ 60 ไม่ไหวต่อเนื่องราว 20 วินาที จะล็อกที่ 30 นิ่งๆ ชั่วคราว แล้วลองกลับไป 60 ให้เอง', '1', ('1', 'เปิด (แนะนำ)'), ('0', 'ปิด (60 ตลอด)'))),
        ('BLOOM', C('BLOOM', 'แสงฟุ้ง (Bloom)', 'ถ้าแสงเอฟเฟกต์ฟุ้งเกินไปให้ปิด การ์ดจอเบาลงเล็กน้อยด้วย', '1', ('1', 'เปิด (แบบเดิมของเกม)'), ('0', 'ปิด'))),
        ('LIGHT', C('LIGHT', 'ความสว่างของฉาก', 'ลดความสว่างของฉาก 3D ทั้งภาพโดยสีไม่เพี้ยน', '0', ('0', 'ค่าเดิมของเกม'), ('1', 'มืดลงเล็กน้อย'), ('2', 'มืดลงมาก'))),
        ('GHOST', C('GHOST', 'ลดภาพซ้อนลางๆ', 'แบบแรงไม่มีภาพซ้อนแต่ขอบจะหยักขึ้น', 'auto', ('auto', 'ลดปานกลาง (แนะนำ)'), ('2', 'ลดแรงสุด (FXAA)'), ('0', 'ปิด (แบบเดิมของเกม)'))),
        ('TEX_POOL', C('TEX_POOL', 'พื้นผิว (ประหยัดแรม)', 'จำกัดแรมที่เกมใช้โหลดพื้นผิว ยิ่งต่ำยิ่งเบลอ อัตโนมัติใช้ 160 MB เฉพาะเครื่องแรม 4 GB', 'auto', ('auto', 'อัตโนมัติ'), ('0', 'เต็ม (ค่าเดิมของเกม)'), ('512', '512 MB'), ('256', '256 MB'), ('160', '160 MB'))),
        ('HEAP', C('HEAP', 'ย้ายแรมของเกมลงที่เก็บ (กันเด้ง)', 'อัตโนมัติจะย้ายเฉพาะส่วนที่ล้นตอนแรมใกล้เต็ม เฉพาะเครื่องแรม 4 GB ต้องมีที่ว่างอย่างน้อย 5 GB', 'auto', ('auto', 'อัตโนมัติ (แนะนำ)'), ('1', 'ย้ายทั้งหมด'), ('0', 'ปิด')))]
    return [r for k, r in all_ if k in has and r['env'] not in old]


def patch(app, p, has, snd):
    b = app.b; notes = []
    name = b'@executable_path/Frameworks/NxPerf.dylib\0'; size = (24 + len(name) + 7) // 8 * 8; end = 32 + app.cmdsize
    if any(b[end:end + size]) or end + size > app.first: sys.exit('no room for another load command in this app')
    struct.pack_into('<6I', b, end, 0xc, size, 24, 2, 0, 0); b[end + 24:end + 24 + len(name)] = name
    struct.pack_into('<II', b, 16, app.ncmds + 1, app.cmdsize + size); lib = app.dylibs + 1
    MAP = {**(HEAP if 'HEAP' in has else {}), **(SOUND if snd else {})}
    if MAP:
        _, _, imps, syms, cnt, fmt, sf = struct.unpack_from('<7I', b, app.cf) if app.cf else [0] * 7
        ent = [(app.cf + imps + 4 * i, u32(b, app.cf + imps + 4 * i)) for i in range(cnt)] if fmt == 1 and not sf and lib < 0xf0 else []; st = {v >> 9 for _, v in ent}; todo = {}
        for a, v in ent:
            q = app.cf + syms + (v >> 9); n = bytes(b[q:b.index(0, q)])
            if n in MAP and not any(v >> 9 < x < (v >> 9) + len(n) for x in st): todo[n] = (a, v, q)
        for part, key in ((HEAP, 'HEAP'), (SOUND, 'SOUND')):
            if key not in has: continue
            if not all(n in todo for n in part): has.discard(key); notes.append(f'{key}: its calls are not all in the import table, left out'); continue
            for n, new in part.items():
                a, v, q = todo[n]; b[q:q + len(n)] = new.ljust(len(n), b'\0'); struct.pack_into('<I', b, a, v & ~0xff | lib)
    if 'SOUND' in has:
        for o in snd: struct.pack_into('<I', b, o, u32(b, o) & ~(0x3f << 16) | 17 << 16)   # the sum at a quarter; the limiter gives the level back
    old = struct.pack('<6I', 0x710b42df, 0x52804388, 0x7a4812c4, 0x52808708, 0x7a4812c4, 0x540000e1); i = b.find(old, 0, app.sec['__TEXT', '__text'][2] + app.sec['__TEXT', '__text'][1])
    low = i > 0 and not i & 3 and b.find(old, i + 4, i + 0x400000) < 0
    if low: struct.pack_into('<6I', b, i, 0x7105a2df, *[0xd503201f] * 4, 0x540000eb)   # output heights: any from 360 up, not 540 / 720 / 1080 only
    return low, notes


def seeds(files, was):
    out, seen = [], set()
    for l in was.splitlines() + [l for f in files for l in open(f, encoding='utf-8', errors='replace').read().splitlines()]:
        f = l.split('\t'); ok = False
        try: ok = f[0] == 'S' and len(f) == 3 and len(f[1]) == 18 and f[2].isdigit() or f[0] == 'C' and len(f) == 2 and len(f[1]) == 18 or f[0] == 'R' and len(f) == 2 and len(f[1]) >= 256 and bool(bytes.fromhex(f[1]))
        except ValueError: pass
        if (ok or l.startswith('#')) and l not in seen: seen.add(l); out.append(l)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('ipa'); a.add_argument('out', nargs='?'); a.add_argument('--check', action='store_true'); a.add_argument('--seed', nargs='*', default=[]); a = a.parse_args()
    if not a.check and not a.out: sys.exit('name the new IPA, or use --check')
    if a.out and os.path.abspath(a.out) == os.path.abspath(a.ipa): sys.exit('the new IPA needs another name: the old one is kept')
    z = zipfile.ZipFile(a.ipa); lj = [n for n in z.namelist() if n.endswith('.app/dm/launcher.json')]
    if len(lj) != 1: sys.exit('no dm/launcher.json: not an app built with NxNative')
    A = lj[0][:-len('dm/launcher.json')]; exe = A + os.path.basename(A[:-1])[:-4]
    if exe not in z.namelist(): sys.exit('the app itself was not found in the IPA')
    app = App(bytearray(z.read(exe)))
    if app.enc: sys.exit('this IPA is encrypted (from the App Store)')
    if any(n.endswith((b'NxPerf.dylib', b'DBPerf.dylib')) for n in app.names): sys.exit('this IPA has it already: start from the one without')
    p, has, snd, no = study(app); j = json.loads(z.read(lj[0]))
    print('game', j.get('game')); print('can take:', ', '.join(sorted(has)) or 'nothing inside the game')
    for k, w in no: print('  left out -', k + ':', w)
    print('places:', {k: hex(v) for k, v in p.items()})
    if a.check: return
    low, notes = patch(app, p, has, snd); [print('  left out -', n) for n in notes]
    lib = bytearray(open(os.path.join(HERE, 'NxPerf.dylib'), 'rb').read()); i = lib.find(PROF); assert lib.count(PROF) == 1
    struct.pack_into('<16s15Q', lib, i + 16, app.uuid, *[p.get(k, 0) for k in FIELDS])
    s = j['settings']; new = rows(has, {x['env'] for x in s}); k = next((i + 1 for i, x in enumerate(s) if x['env'] == 'DM_FPS_TARGET'), 0); s[k:k] = new
    if low:
        for x in s:
            if x['env'] == 'DM_OUTPUT_SCALE': have = {o[0] for o in x['options']}; x['options'][1:1] = [o for o in (['360', '360p'], ['480', '480p']) if o[0] not in have]
    put = {exe: bytes(app.b), lj[0]: json.dumps(j, ensure_ascii=False, indent=1).encode()}; m = A + 'dm/pso_manifest.tsv'
    if a.seed:
        r = seeds(a.seed, z.read(m).decode() if m in z.namelist() else ''); put[m] = ('\n'.join(r) + '\n').encode(); print('shader list:', sum(not x.startswith('#') for x in r), 'rows')
    with zipfile.ZipFile(a.out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as o:
        for e in z.infolist():
            c = copy.copy(e); d = put.pop(e.filename, None)
            if d or e.is_dir() or e.file_size < 64 << 20: o.writestr(c, d or z.read(e), compress_type=e.compress_type); continue
            with z.open(e) as r, o.open(c, 'w', force_zip64=True) as w: shutil.copyfileobj(r, w, 8 << 20)   # the shader library is larger than the memory of a hosted Mac
        x = z.getinfo(exe)
        for n, d in {**put, A + 'Frameworks/NxPerf.dylib': bytes(lib)}.items():
            c = zipfile.ZipInfo(n, x.date_time); c.external_attr = x.external_attr; c.create_system = x.create_system; o.writestr(c, d, compress_type=zipfile.ZIP_DEFLATED)
    if zipfile.ZipFile(a.out).testzip(): sys.exit('the new IPA is damaged')
    print('written', a.out, '- new rows:', [x['env'] for x in new], '- 360p / 480p output:', 'yes' if low else 'no')


main()
