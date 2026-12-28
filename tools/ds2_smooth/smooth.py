#!/usr/bin/env python3
"""Adds NxPerf (tools/mk1/nxperf) to the finished Demon Slayer 2 IPA, in place.

  python3 smooth.py game.ipa

Differs from port.py in two ways: the 6.8 GB shader image is never read into memory, and the memory
options are on by default. NxPerf's automatic setting only acts below 5 GB of RAM, but a 6 GB A15
phone also ends this game at its limit (footprint 4.05 GB, 46 MB left).
"""
import json, os, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path

NXPERF = Path(__file__).resolve().parents[1] / 'mk1/nxperf'
TITLE = '0100AD80208A8000'
NEED = {'HEAP', 'TEX_POOL'}   # without these the new IPA would not be worth installing
DEFAULTS = {'DM_PF_HEAP': '1', 'DM_PF_TEX_POOL': '160', 'DM_PF_3D': '75', 'DM_PF_GHOST': '0', 'DM_FPS_TARGET': '30'}


def load_port():
    path = NXPERF / 'port.py'
    code = path.read_text(encoding='utf-8')
    assert code.rstrip().endswith('\nmain()')
    space = {'__file__': str(path), '__name__': 'nxperf_port'}
    exec(compile(code.rstrip()[:-len('main()')], str(path), 'exec'), space)
    seen = space['SCREEN_SEEN'] = []

    def screen(d, f):   # Unreal 5 may register r.ScreenPercentage with 0 (= automatic), which NxPerf reads as 100
        seen.append((d, f))
        return f is not None and (abs(f - 100) < 1e-6 or f == 0)
    space['CVARS']['screen'] = ('r.ScreenPercentage', screen)
    return space


def set_defaults(settings, has):
    wanted = {k: v for k, v in DEFAULTS.items() if k != 'DM_PF_3D' or '3D' in has}
    for row in settings:
        if row['env'] in wanted:
            value = wanted[row['env']]
            if value not in [str(o[0]) for o in row['options']]:
                sys.exit(f"{row['env']} has no choice {value}")
            row['default'] = value
    missing = set(wanted) - {r['env'] for r in settings}
    if missing:
        sys.exit(f'launcher rows not found: {sorted(missing)}')
    return wanted


def replace(ipa, files, order):
    """Replaces or adds a few entries; zip copies all the others without unpacking them."""
    with tempfile.TemporaryDirectory(dir=ipa.parent) as tmp:
        for name, (data, mode) in files.items():
            path = Path(tmp, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(mode)
        subprocess.run(['zip', '-q', str(ipa), *files], cwd=tmp, check=True)
    with zipfile.ZipFile(ipa) as z:
        names = z.namelist()
        if sorted(names) != sorted(set(order) | set(files)):
            sys.exit('the entries of the new IPA are not the expected ones')
        for name, (data, _) in files.items():
            if z.read(name) != data:
                sys.exit('not written correctly: ' + name)


def main(ipa):
    port = load_port()
    with zipfile.ZipFile(ipa) as z:
        order = z.namelist()
        menu, = [n for n in order if n.endswith('.app/dm/launcher.json')]
        root = menu[:-len('dm/launcher.json')]
        exe = root + os.path.basename(root[:-1])[:-4]
        launcher = json.loads(z.read(menu))
        app = port['App'](bytearray(z.read(exe)))
    if str(launcher.get('game', '')).upper() != TITLE:
        sys.exit(f"not Demon Slayer 2: {launcher.get('game')}")
    if app.enc or any(n.endswith((b'NxPerf.dylib', b'DBPerf.dylib')) for n in app.names):
        sys.exit('start from the original IPA: this one is encrypted or has NxPerf already')
    places, has, sound, left_out = port['study'](app)
    print('r.ScreenPercentage defaults seen:', port['SCREEN_SEEN'])
    print('can take:', ', '.join(sorted(has)))
    for what, why in left_out:
        print('left out:', what, '-', why)
    _, notes = port['patch'](app, places, has, sound)
    for note in notes:
        print('left out:', note)
    if NEED - has:
        sys.exit(f'needed options do not fit this build: {sorted(NEED - has)}')
    lib = bytearray((NXPERF / 'NxPerf.dylib').read_bytes())
    mark = port['PROF']
    assert lib.count(mark) == 1
    struct.pack_into('<16s15Q', lib, lib.find(mark) + 16, app.uuid, *[places.get(k, 0) for k in port['FIELDS']])
    rows = launcher['settings']
    new = port['rows'](has, {r['env'] for r in rows})
    at = next((i + 1 for i, r in enumerate(rows) if r['env'] == 'DM_FPS_TARGET'), 0)
    rows[at:at] = new
    wanted = set_defaults(rows, has)
    replace(ipa, {
        exe: (bytes(app.b), 0o755),
        menu: (json.dumps(launcher, ensure_ascii=False, indent=1).encode(), 0o644),
        root + 'Frameworks/NxPerf.dylib': (bytes(lib), 0o755),
    }, order)
    print('added:', ', '.join(r['env'] for r in new))
    print('defaults:', wanted)


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
