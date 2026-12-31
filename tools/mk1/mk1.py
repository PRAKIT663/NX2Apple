#!/usr/bin/env python3
"""Steps of .github/workflows/build-mortal-kombat-1.yml. Run from the engine checkout (nxnative-nobc), with the work folder in $MK1_WORK.

  links             the form of every link in the secrets, all at once, before anything is installed or downloaded
  download          the links -> <label>.download and prod.keys
  space <GB>        stop when less than this is free
  unpack            the downloads (<label>.download: NSP, NSZ, XCI, XCZ, or a RAR / 7z / ZIP with them) -> games/
  packages          what each package really holds, by its content metas; stops on anything that is not this game
  convert           NSZ and XCZ -> NSP and XCI, one at a time; each source goes as soon as its result is whole, so the disk never holds both of all of them
  survey            the packer's survey of the code modules and file list -> check/survey.md and check/game.tsv
  allocator         whether the packer replaces Unreal's own allocator, which stops the game on an iPhone (alloc.py) -> check/allocator.md; a build stops here when it does not
  profile <file>    the reviewed game.tsv against the survey of these files -> the packer's profile folder
  dlc               the DLC packages, one by one: ticket, game, update needed, data, shaders -> aoc/<index>.img and dlc.json. A DLC that fails is left out with the reason
  nxdlc             aoc/ -> out-dlc/*.nxdlc for the app's Documents/DLC folder
  build <args...>   the packer, with aoc/ as its DLC (none when it is empty)
  mask <in> <out>   a log without keys, hashes, addresses and runner paths
  verify <ipa>      the finished IPA: no game files or packages inside, the DLC folder switched on, exactly the DLC of dlc.json"""
import importlib.util, json, os, plistlib, re, shutil, struct, subprocess, sys, time, zipfile, zlib
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

APP = 0x01006560184E6000
UPDATE, AOC = APP + 0x800, APP + 0x1000
PACKAGES = ('.nsp', '.nsz', '.xci', '.xcz')
ARCHIVES = (b'Rar!\x1a\x07', b'7z\xbc\xaf\x27\x1c', b'PK\x03\x04')


def fail(text): raise SystemExit(f'::error::{text}')


def work(): return Path(os.environ['MK1_WORK'])


def summary(text):
    print(text)
    if p := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(p, 'a', encoding='utf-8') as f: f.write(text + '\n')


def version_text(v): return f'1.{v // 65536}.0 (v{v})' if v % 65536 == 0 else f'v{v}'


# ---- links ----
# In the order they are downloaded: the small ones first, so a bad link shows before the 45 GB
LINKS = (('KEYS_URL', 'Keys_URL', 'prod.keys'), ('DLC_URL', 'MK1_DLC_URL', 'dlc.download'), ('GAME_URL', 'MK1_GAME_URL', 'base.download'), ('UPDATE_URL', 'MK1_UPDATE_URL', 'update.download'))


def link(url, keys=False):
    """('drive', file ID), ('direct', address), or (None, what is wrong) without the address. Game, update and DLC accept HTTPS GoFile direct links as well as Drive."""
    url = url.strip()
    if len(url.split()) > 1 and any(re.match(r'https?:', x) for x in url.split()[1:]): return None, 'more than one link'
    if re.search(r'[\r\n]', url): return None, 'more than one line'
    if re.fullmatch(r'[-\w]{20,}', url): return 'drive', url
    try: u = urlparse(url); host = u.hostname or ''
    except ValueError: return None, 'not a link'
    if host in ('drive.google.com', 'www.drive.google.com', 'drive.usercontent.google.com', 'docs.google.com'):
        if '/folders/' in u.path: return None, 'a Google Drive folder; the link of one file is needed'
        m = re.search(r'/d/([-\w]{20,})', u.path); ident = m[1] if m else parse_qs(u.query).get('id', [''])[0]
        return ('drive', ident) if re.fullmatch(r'[-\w]{20,}', ident) else (None, 'a Google Drive link without a file ID')
    if u.scheme == 'https' and (host == 'gofile.io' or host.endswith('.gofile.io')):
        if keys or (u.username is None and re.fullmatch(r'/download/direct/[^/]+/.+', u.path)):
            return 'direct', quote(url, safe="%/:=&?~+!$,;@()*[]'")   # a file name copied with spaces or other letters
    return None, 'expected a Google Drive file or HTTPS GoFile direct link' if host else 'not a link'


def addresses(env):
    """The links in one secret: MK1_DLC_URL may hold several, on lines of their own or with spaces between; a copy of the same link counts once"""
    text = os.environ.get(env, '').strip()
    if env != 'DLC_URL': return [text] if text else []
    return list(dict.fromkeys(p.strip(' \t,;') for line in text.splitlines() for p in re.split(r'[\s,;]+(?=https?://)', line) if p.strip(' \t,;')))


def links():
    rows, bad = [], []
    for env, name, _ in LINKS:
        urls = addresses(env)
        for i, url in enumerate(urls or ['']):
            kind, why = link(url, env == 'KEYS_URL') if url else (None, 'empty')
            label = f'{name} (link {i + 1} of {len(urls)})' if len(urls) > 1 else name
            rows.append(f'| {label} | {"ok" if kind else why} |')
            if not kind and (url or env in ('KEYS_URL', 'GAME_URL')): bad.append(f'{label}: {why}')
    summary('### Links\n\n| secret | form |\n|---|---|\n' + '\n'.join(rows))
    if bad: fail('; '.join(bad))


def direct(url, out):
    """A direct address: in ranges, else in one piece. The result has the fields of a finished process, and never the address"""
    import fetch
    try: fetch.fetch(url, out); return subprocess.CompletedProcess([], 0, '', '')
    except Exception as e:
        print(f'  in parts: {e if type(e) is OSError and not e.errno else fetch.reason(e)}; trying in one piece', flush=True)
    return subprocess.run(['curl', '-sSL', '--proto', '=https', '--fail', '--retry', '3', '-A', 'Mozilla/5.0', '-o', str(out), url], capture_output=True, text=True, errors='replace')


def download():
    for env, name, target in LINKS:
        urls = addresses(env)
        if not urls: print(f'{name}: not set, left out')
        for i, url in enumerate(urls): fetch_one(env, f'{name} (link {i + 1} of {len(urls)})' if len(urls) > 1 else name, url, work() / (f'{i + 1}-{target}' if i else target))
    keys().chmod(0o600)


def fetch_one(env, name, url, out):
    kind, where = link(url, env == 'KEYS_URL')
    if not kind: fail(f'{name}: {where}')
    # the tools' output can hold the address, so it is not shown
    print(f'{name}: downloading', flush=True)
    r = subprocess.run(['gdown', where, '-O', str(out)], capture_output=True, text=True, errors='replace') if kind == 'drive' else direct(where, out)
    if r.returncode or not out.is_file() or not out.stat().st_size:
        text = r.stdout + r.stderr
        why = 'too many downloads of this file lately (Drive quota)' if re.search(r'quota|too many users', text, re.I) else 'sharing is off or the file is gone' if re.search(r'permission|public link|not found|404|403', text, re.I) else 'the download did not finish'
        out.unlink(missing_ok=True)
        fail(f'{name}: {why}.' + (' To build without DLC, turn include_dlc off.' if env == 'DLC_URL' else ''))
    with open(out, 'rb') as f: page = f.read(512).lstrip()[:15].lower()
    if page.startswith((b'<!doctype html', b'<html')): fail(f'{name}: a web page came instead of the file (sharing off or Drive quota).')
    print(f'{name}: {out.stat().st_size:,} bytes', flush=True)


# ---- files ----
def space(gb):
    free = shutil.disk_usage(work()).free / 2**30
    summary(f'Free disk: {free:.0f} GB (needed here: {gb:.0f} GB)')
    if free < gb: fail(f'Only {free:.0f} GB free; this step needs {gb:.0f} GB.')


def package_kind(path):
    with open(path, 'rb') as f:
        head = f.read(0x104)
    if head[:4] == b'PFS0': return '.nsp'
    if head[0x100:0x104] == b'HEAD': return '.xci'
    return None


def pfs0_names(path):
    """The file names in an NSP or NSZ; [] for a cartridge image"""
    with open(path, 'rb') as f:
        head = f.read(16)
        if head[:4] != b'PFS0': return []
        count, size = struct.unpack_from('<II', head, 4)
        if count > 1 << 20 or size > 1 << 26: return []
        rows, names = f.read(count * 0x18), f.read(size)
    if len(rows) != count * 0x18 or len(names) != size: return []
    return [names[o:names.find(b'\0', o) if names.find(b'\0', o) >= 0 else None].decode(errors='replace') for o in (struct.unpack_from('<I', rows, i * 0x18 + 0x10)[0] for i in range(count))]


def open_archive(src, into):
    """Unpacks a ZIP, 7z or RAR into the empty folder into. False when it cannot be done"""
    into.mkdir()
    with open(src, 'rb') as f: head = f.read(8)
    if head.startswith(b'PK\x03\x04'):   # names in a ZIP cannot leave the folder: extract() strips drives, roots and ".."
        try:
            with zipfile.ZipFile(src) as z: z.extractall(into)
            return True
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, zlib.error): return False
    return subprocess.run(['unar', '-q', '-o', str(into), str(src)], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0


def is_archive(path):
    with open(path, 'rb') as f: return f.read(8).startswith(ARCHIVES)


def unpack():
    """base and update -> games/, DLC -> dlc-in/: the packer only ever sees DLC that passed the checks. An archive may hold many packages, or archives with them (one level)"""
    for label, folder in (('base', 'games'), ('update', 'games'), ('dlc', 'dlc-in')):
        dst = work() / folder; dst.mkdir(exist_ok=True); n = 0
        for src in sorted(work().glob(f'*{label}.download')): n = unpack_one(label, src, dst, n)


def unpack_one(label, src, dst, n):
    """One download of label into dst, its packages numbered from n; returns the next number"""
    def stop(text):
        if label != 'dlc': fail(text)
        summary(f'**DLC: {text} The game is built without it.**')
    rooms, found = [], [src]
    if is_archive(src):
        rooms.append(work() / f'unpacked-{label}'); ok = open_archive(src, rooms[0]); src.unlink()
        if not ok: stop(f'The {label} archive could not be unpacked: damaged, incomplete or with a password.'); shutil.rmtree(rooms[0], ignore_errors=True); return n
        files = sorted(p for p in rooms[0].rglob('*') if p.is_file() and not p.is_symlink() and not p.name.startswith('._'))
        found = [p for p in files if p.suffix.lower() in PACKAGES]
        for i, inner in enumerate(p for p in files if p.suffix.lower() in ('.zip', '.7z', '.rar') and is_archive(p)):
            rooms.append(work() / f'unpacked-{label}-{i}')
            if not open_archive(inner, rooms[-1]): stop(f'{inner.name} inside the {label} archive could not be unpacked.'); continue
            inner.unlink(); found += sorted(p for p in rooms[-1].rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in PACKAGES and not p.name.startswith('._'))
        if not found: stop(f'The {label} archive holds no NSP, NSZ, XCI or XCZ.')
    for p in found:
        kind = package_kind(p)
        if not kind: stop(f'{p.name}: not a Switch package (a web page or a cut off download?).'); continue
        packed = any(x.endswith('.ncz') for x in pfs0_names(p)) or p.suffix.lower() == '.xcz'
        out = dst / f'{label}-{n}{ {".nsp": ".nsz", ".xci": ".xcz"}[kind] if packed else kind}'; n += 1
        shutil.move(p, out); print(f'{out.name}: {out.stat().st_size:,} bytes')
    for r in rooms: shutil.rmtree(r, ignore_errors=True)
    return n


# ---- the packer, as a module ----
def packer():
    path = Path('scripts/build_ipa_from_nsp.py').resolve()
    if str(path.parent) not in sys.path: sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('build_ipa_from_nsp', path); m = importlib.util.module_from_spec(spec); sys.modules[spec.name] = m; spec.loader.exec_module(m)
    if sys.platform != 'darwin': m.find_nx_extract = lambda repo, env: portable()   # the engine's nx_extract is a Mac program
    return m


def portable():
    """nx_extract built from the engine's source by dlc_requires.py, as one command"""
    dll, cmd = work() / 'requires/out/nx_extract.dll', work() / 'requires/nx_extract'
    if not dll.is_file(): fail('The package reader was not built.')
    if not cmd.is_file(): cmd.write_text(f'#!/bin/sh\nexec dotnet "{dll}" "$@"\n'); cmd.chmod(0o755)
    return cmd


def keys(): return work() / 'prod.keys'


def contents(m, folder='games'):
    paths = sorted(p for p in (work() / folder).iterdir() if p.suffix.lower() in PACKAGES) if (work() / folder).is_dir() else []
    if not paths:
        if folder == 'games': fail('No game packages.')
        return {}
    try:
        with m.package_reader(Path.cwd(), keys(), m.tool_env()) as r: return r.contents(paths)
    except m.BuildError as e: fail(f'The packages could not be read: {str(e).splitlines()[0][:200]}')


def sort_contents(found):
    """({'base': [(version, path)], 'update': ..., 'dlc': [(index, version, path)]}, problems) of {path: [(type, title ID, version)] or why}"""
    out, bad = {'base': [], 'update': [], 'dlc': []}, []
    for path, metas in found.items():
        if isinstance(metas, str) or not metas: bad.append(f'{path.name}: {metas or "no contents"}'); continue
        for _, tid, ver in metas:
            if tid == APP: out['base'].append((ver, path))
            elif tid == UPDATE: out['update'].append((ver, path))
            elif AOC < tid <= AOC + 2000: out['dlc'].append((tid - AOC, ver, path))
            else: bad.append(f'{path.name}: {tid:016X} is not Mortal Kombat 1 ({APP:016X})')
    if len({p for _, p in out['base']}) != 1: bad.append(f'{len(out["base"])} base games; exactly one is needed')
    return out, bad


def packages(m=None):
    out, bad = sort_contents(contents(m or packer()))
    lines = ['### Packages', '', '| what | version | file | bytes |', '|---|---|---|---|']
    lines += [f'| {k} | {version_text(v)} | {p.name} | {p.stat().st_size:,} |' for k in ('base', 'update') for v, p in out[k]]
    if not out['update']: lines += ['', 'No update: the base version would be built.']
    if out['dlc']: lines += ['', f'{len(out["dlc"])} DLC in the game packages. They are checked with the others.']
    summary('\n'.join(lines))
    if bad: fail('; '.join(bad))
    return out


def convert():
    m = packer(); env = m.tool_env()
    for folder in ('games', 'dlc-in'):
        for p in sorted((work() / folder).iterdir()) if (work() / folder).is_dir() else []:
            if p.suffix.lower() not in ('.nsz', '.xcz'): continue
            tmp = work() / 'convert'; shutil.rmtree(tmp, ignore_errors=True)
            try:
                done = m.decompress_nsz(work() / folder, APP, {'base': p, 'base_version': 0, 'updates': [], 'dlc': []}, keys(), env, tmp)['base']
                dst = p.with_suffix(done.suffix); shutil.move(done, dst); p.unlink(); print(f'{dst.name}: {dst.stat().st_size:,} bytes')
            except m.BuildError as e:
                why = masked(str(e).splitlines()[0])[:200]
                if folder == 'games': fail(f'{p.name} could not be converted: {why}')
                p.unlink(); summary(f'**DLC: {p.name} could not be converted and is left out: {why}**')
            finally: shutil.rmtree(tmp, ignore_errors=True)
    m.PROG.close(ok=True)


# ---- survey and profile ----
def survey():
    m = packer(); pack = m.survey; check = work() / 'check'; shutil.rmtree(check, ignore_errors=True); check.mkdir()
    def surveyed(nsp_dir, app, *a, **k):   # what the packer's own survey returns, and from it the profile it would write
        facts = pack(nsp_dir, app, *a, **k)
        report = next(iter(sorted(work().glob('games/*_survey/survey.md'))), None)
        if report: shutil.copyfile(report, check / 'survey.md')
        m.write_profile(check / 'profile', app, dict(facts, survey='check run')); shutil.copyfile(check / 'profile/game.tsv', check / 'game.tsv'); shutil.rmtree(check / 'profile')
        return facts
    m.survey = surveyed
    code = m.cli([str(work() / 'games'), '-k', str(keys()), '--title-id', f'{APP:016X}', '--survey-only', '--provisional', '--progress', 'off'])
    if code: raise SystemExit(code)
    if not (check / 'game.tsv').is_file(): fail('The survey ended without a profile.')
    if (check / 'survey.md').is_file(): mask(check / 'survey.md', check / 'survey.md', hashes=False)
    exefs = next(iter(work().glob('games/*_survey/extract/ExeFS')), None)
    if exefs:
        shutil.copyfile(exefs / 'main', work() / 'main.nso')   # for allocator()
        runtime(m, exefs)
        try:
            sys.path.insert(0, str(Path('dm/tools').resolve())); lines, text = frame_rate(exefs / 'main')
            with open(check / 'game.tsv', 'a', encoding='utf-8') as f: f.write('\n'.join(lines) + ('\n' if lines else ''))
        except Exception as e: text = f'could not be read ({type(e).__name__}); the launcher starts at Automatic'
        summary('### Frame rate\n\n' + text)
    rows = read_profile(check / 'game.tsv')
    summary('### Profile read from the files\n\n```\n' + '\n'.join('\t'.join(r) for r in rows if r[0] in ('build', 'modules', 'mem_reserve', 'romfs_marker')) + '\n```')


def allocator():
    import alloc
    sys.path.insert(0, str(Path('dm/tools').resolve())); path = work() / 'main.nso'
    if not path.is_file(): fail('The survey left no main module to look at.')
    ok, text = alloc.report(path); check = work() / 'check'; check.mkdir(exist_ok=True)
    head = {True: 'replaced by the app\'s own', False: 'NOT replaced: the game would stand still on an iPhone or iPad before its first picture', None: 'no FMallocBinned3 found in this main'}[ok]
    text = f'### Unreal\'s allocator: {head}\n\n```\n{text}\n```'; summary(text); (check / 'allocator.md').write_text(text + '\n', encoding='utf-8')
    if not ok and os.environ.get('MODE') == 'build': fail('Unreal\'s allocator is not replaced, so the IPA would not start. The report is above.')


def frame_rate(main):
    """(the lines for the profile, text for the summary): whether Unreal's own frame rate settings are found in this main, so 30 and 60 change the frames and not the game's speed"""
    import nso, ue_cvar, ue_fixed_rate
    m = nso.read(str(main)); img, at = bytes(m.image), (m.text_end, m.segments[1][0], m.segments[2][0])
    found, _ = ue_cvar.find_all(img, *at); ptr, _, _, why = ue_fixed_rate.find(img, *at)
    limit, sync = found.get('t.MaxFPS'), found.get('rhi.SyncInterval')
    text = f't.MaxFPS: {"found" if limit is not None else "not found"}; rhi.SyncInterval: {"found" if sync is not None else "not found"}; fixed frame rate: {"found" if ptr is not None else why}'
    if limit is None and ptr is None: return [], text + '. 30 fps would only hide frames, and may slow the game: the launcher starts at Automatic'
    return ['', '# ---- Frame rate ----', f'# {text}', '# The Switch game runs at up to 60. The host writes the rate chosen in the launcher into the engine. Compare the speed at 30 and 60 before release', 'fps_target\t60'], text + ('. The host sets the limit, and the engine steps by it' if ptr is not None else '. Only the limit is set: whether the game keeps its speed at 30 must be seen on a phone. If it is slow, use 60')


def read_profile(path): return [l.rstrip('\r').split('\t') for l in Path(path).read_text(encoding='utf-8').split('\n') if l.strip() and not l.startswith('#')]


def profile_problems(reviewed, fresh):
    rows, now = {r[0]: r[1:] for r in reviewed if r[0] != 'build'}, {r[0]: r[1:] for r in fresh if r[0] != 'build'}
    builds, want = {r[1]: r[2:] for r in reviewed if r[0] == 'build' and len(r) > 2}, next(r for r in fresh if r[0] == 'build')
    bad = [f'{r[0]} still says TODO' for r in reviewed if any('TODO' in c for c in r)]
    if rows.get('title_id', [''])[0].upper() != f'{APP:016X}': bad.append('title_id is another game')
    if rows.get('package') != [want[1]]: bad.append(f'package is {rows.get("package")}, the files are {want[1]}')
    if want[1] not in builds: bad.append(f'no build row for {want[1]}')
    else:
        ids = lambda cells: dict(c.split('=', 1) for c in cells if '=' in c)
        a, b = ids(builds[want[1]]), ids(want[2:])
        bad += [f'build ID of {k} is {a.get(k, "missing")}, the file has {v}' for k, v in b.items() if a.get(k, '').lower() != v.lower()]
    for k in ('modules', 'romfs_marker'):
        if not rows.get(k, [''])[0]: bad.append(f'{k} is missing')
    return bad


def profile(path):
    if not Path(path).is_file(): fail(f'{Path(path).name} is not in the repository yet. Do a "check" run, review its game.tsv and save it as tools/mk1/profile/game.tsv.')
    bad = profile_problems(read_profile(path), read_profile(work() / 'check/game.tsv'))
    if bad: fail('The profile does not fit these files: ' + '; '.join(bad))
    m = packer(); dst = work() / 'profile' / f'{APP:016X}'; shutil.rmtree(dst, ignore_errors=True); dst.mkdir(parents=True)
    shutil.copyfile(path, dst / 'game.tsv')
    for n, text in m.EMPTY_TABLES.items(): (dst / n).write_text(text, encoding='utf-8')
    summary('Profile: reviewed file, every build ID equals the files\'.')


# ---- DLC ----
def requires(paths):
    """{DLC title ID: (its game, the update it needs)} by the second reader (dlc_requires.py), {} when it is not there or fails"""
    dll = work() / 'requires/out/nx_extract.dll'
    if not dll.is_file() or not paths: return {}
    r = subprocess.run(['dotnet', str(dll), str(keys()), '--contents', *map(str, paths)], capture_output=True, text=True, errors='replace')
    return {int(m[1], 16): (int(m[2], 16), int(m[3])) for m in re.finditer(r'^requires ([0-9a-f]{16}) ([0-9a-f]{16}) (\d+)\s*$', r.stdout, re.M)}


def dlc_problem(tid, tickets, need, game):
    """Why this DLC is left out before anything is extracted, or ''. need: (its game, the update it needs) or None; game: the version that is built"""
    if not AOC < tid <= AOC + 2000: return f'not a DLC of Mortal Kombat 1 ({tid:016X})'
    if f'{tid:016x}' not in tickets: return 'no ticket: use a dump of your own DLC with its ticket kept (unlockers are not taken)'
    if need is None: return 'the update it needs could not be read'
    if need[0] != APP: return f'made for another game ({need[0]:016X})'
    if need[1] > game: return f'needs update {version_text(need[1])}, the files are {version_text(game)}'
    return ''


def dlc():
    m = packer(); game = sort_contents(contents(m))[0]; out = work() / 'aoc'; shutil.rmtree(out, ignore_errors=True); out.mkdir()
    version = max((v for v, _ in game['update'] + game['base']), default=0)
    seen, rows = {}, []
    everything = {**contents(m), **contents(m, 'dlc-in')}
    for path, metas in everything.items():
        if isinstance(metas, str) or not metas: rows.append({'dlc': '?', 'version': 0, 'file': path.name, 'needs': None, 'ok': False, 'why': f'could not be read: {metas or "no contents"}'}); continue
        for kind, tid, ver in metas:
            if tid in (APP, UPDATE):
                if path.parent.name == 'dlc-in': rows.append({'dlc': '?', 'version': ver, 'file': path.name, 'needs': None, 'ok': False, 'why': 'a base game or update, not a DLC'})
                continue
            seen.setdefault(tid, []).append((ver, path))
    need = requires(sorted({p for c in seen.values() for _, p in c}))
    if seen:
        sys.path.insert(0, str(Path('dm/tools').resolve())); import make_nxdlc as mk, romfs_image as ri
        nx, env = m.find_nx_extract(Path.cwd(), m.tool_env()), m.tool_env()
        main_nso = next(iter(work().glob('games/*_survey/extract/ExeFS/main')), None)
    for tid, copies in sorted(seen.items()):
        ver, path = max(copies, key=lambda c: (c[0], c[1].stat().st_size)); i = tid - AOC; img = out / f'{i}.img'
        for v, p in copies:
            if p != path: rows.append({'dlc': i, 'version': v, 'file': p.name, 'needs': None, 'ok': False, 'why': f'a second copy; {path.name} is used'})
        row = {'dlc': i, 'version': ver, 'file': path.name, 'needs': need.get(tid, (0, None))[1], 'ok': False, 'why': dlc_problem(tid, {n[:16].lower() for n in pfs0_names(path) if n.lower().endswith('.tik')}, need.get(tid), version)}
        rows.append(row)
        if row['why']: continue
        r = subprocess.run([str(nx), str(keys()), '--aoc', str(path), str(img), '--romfs-image', f'{tid:016x}'], capture_output=True, text=True, errors='replace', env=env)
        try:
            if r.returncode or not img.is_file(): raise ValueError(f'could not be extracted (exit {r.returncode})')
            row['data'] = any(not d and size for d, _, size in ri.read_index(img).values()); ri.identity(img); row['shaders'] = mk.shaders(img, [str(main_nso)] if main_nso else ())
            if row['shaders'] == 'yes': raise ValueError('has shaders of its own, which this engine version does not translate')
            row['ok'], row['why'] = True, 'ready' + ('' if row['data'] else '; no data of its own, only the licence') + ('; shaders cannot be told' if row['data'] and not row['shaders'] else '')
        except (ValueError, OSError, struct.error, AssertionError) as e: row['why'] = str(e) or 'damaged image'; img.unlink(missing_ok=True)
    good = [r['dlc'] for r in rows if r['ok']]
    (work() / 'dlc.json').write_text(json.dumps({'found': len(rows), 'ready': good, 'game': version, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf-8')
    if (work() / 'check').is_dir(): shutil.copyfile(work() / 'dlc.json', work() / 'check/dlc.json')
    if not rows: summary('### DLC\n\nNone. The game is built without DLC.'); return
    summary(f'### DLC: found {len(rows)}, passed {len(good)}, not passed {len(rows) - len(good)} (update {version_text(version)})\n\n| DLC | version | needs | file | result |\n|---|---|---|---|---|\n' + '\n'.join(
        f'| {r["dlc"]} | {version_text(r["version"])} | {"?" if r["needs"] is None else version_text(r["needs"])} | {r["file"]} | {r["why"]} |' for r in rows))
    if not good: print('::warning::No DLC can be used. The game is built without DLC.')


def nxdlc():
    sys.path.insert(0, str(Path('dm/tools').resolve())); import make_nxdlc as mk
    info = json.loads((work() / 'dlc.json').read_text(encoding='utf-8')); out = work() / 'out-dlc'; out.mkdir(exist_ok=True); lines = []
    for r in info['rows']:
        if not r['ok']: continue
        name = f'{AOC + r["dlc"]:016X}.nxdlc'
        try: mk.make(work() / f'aoc/{r["dlc"]}.img', out / name, APP, r['dlc'], r['version'], r['needs'] or 0, f'DLC {r["dlc"]}', r['shaders']); lines.append(f'- {name}: made')
        except (ValueError, OSError, struct.error) as e: lines.append(f'- {name}: left out: {e}')
    summary(f'### .nxdlc files: {len(list(out.glob("*.nxdlc")))} of {info["found"]} DLC\n\n' + '\n'.join(lines))
    if not any(out.glob('*.nxdlc')): fail('No .nxdlc was made; see the tables.')


def build_args():
    """The packer's arguments, in one place: preflight tests the ones build uses"""
    w = work()
    return [str(w / 'games'), '-k', str(keys()), '-o', str(w / 'MortalKombat1.ipa'), '--title-id', f'{APP:016X}', '--provisional', '--profile-out', str(w / 'profile'), '--romfs', 'separate',
            '--keep-extracted', '--allow-other-metal', '--env-file', str(w / 'mk1.env'), '--progress', 'lines', '--show-fps' if os.environ.get('SHOW_FPS') == 'true' else '--no-show-fps']


def preflight():
    """The build's own arguments, read by the packer before hours of download: nothing is built"""
    m = packer(); a = m.parse_args(build_args())
    if not re.fullmatch(r'[0-9A-Fa-f]{16}', a.title_id or '') or int(a.title_id, 16) != APP: fail(f'TITLE_ID is {a.title_id}, not {APP:016X}.')
    if (a.romfs, a.keep_extracted, a.provisional) != ('separate', True, True) or Path(a.nsp_dir) != work() / 'games' or Path(a.profile_out) != work() / 'profile': fail('The packer reads the build arguments another way.')
    bad = profile_problems(p := read_profile(Path(__file__).parent / 'profile/game.tsv'), p)
    if bad: fail('The profile is not ready: ' + '; '.join(bad))
    print('The packer takes the build arguments.')


def pack():
    """The packer as it is, except that its DLC are the images dlc() left in aoc/. They go the usual way from there: the shader split, <App>/aoc, DM_AOC_DIR, the host's nn::aoc and nn::fs functions"""
    m = packer(); aoc = work() / 'aoc'; have = aoc.is_dir() and any(aoc.glob('*.img'))
    m.extract_aoc = lambda *a, **k: aoc if have else None
    # After the shaders the packer opens the packages once more, for the list of the application's programs. They are gone by then (build), so the list is read right after the extraction
    listed, extract, discover = {}, m.extract, m.discover_sibling_programs
    def extract_and_list(nx, keys, ex, ver, b, u, logs, app, repo, *a, **k):
        out = extract(nx, keys, ex, ver, b, u, logs, app, repo, *a, **k); listed[app, b, u] = m.list_nsp_programs(nx, keys, b, u, app, logs / f'programs_first_{ver}.log', None)
        print(f'Programs besides the main one: {len(listed[app, b, u])}', flush=True); return out
    m.extract = extract_and_list
    m.discover_sibling_programs = lambda fam, app, b, u, *a, **k: listed[app, b, u] if (app, b, u) in listed else discover(fam, app, b, u, *a, **k)
    raise SystemExit(m.cli(build_args()))


# ---- does the game reach the host's DLC code? ----
def host_functions():
    """The guest functions the host puts its own in place of, by the sources that are built into the app"""
    return {n for p in Path('dm/host').glob('*.c') for n in re.findall(r'\bHLE(?:_FORCE(?:_DIRECT|_ALIAS)?)?\("(_Z\w+)"', p.read_text(encoding='utf-8', errors='replace'))}


def aoc_functions(symbols, host):
    """[(function, whether the host answers it)] of the DLC functions a module imports"""
    names = sorted({n for n, defined, _ in symbols if not defined and ('AddOnContent' in n or n.startswith('_ZN2nn3aoc'))})
    return [(n, n in host) for n in names]


def runtime(m, exefs):
    from profile_guess import nso
    import nso_syms
    lines, host = [], host_functions()
    for p in sorted(p for p in exefs.iterdir() if p.name == 'main' or p.name.startswith('subsdk')):
        try: lines += [f'| {p.name} | {n} | {"yes" if ok else "NO"} |' for n, ok in aoc_functions(nso_syms.dynsyms(nso(p)[0]), host)]
        except (AssertionError, KeyError, IndexError, ValueError, struct.error) as e: lines.append(f'| {p.name} | symbols could not be read | {type(e).__name__} |')
    text = '### DLC functions the game calls\n\n' + ('| module | function | answered by the host |\n|---|---|---|\n' + '\n'.join(lines) if lines else 'None found by name: the game may ask for DLC another way, so DLC in this build is not proven.')
    summary(text); (work() / 'check/dlc-runtime.md').write_text(text + '\n', encoding='utf-8')


# ---- log and result ----
def masked(text, hashes=True):
    if hashes: text = re.sub(r'\b[0-9A-Fa-f]{32,}\b', '<hex>', text)
    text = re.sub(r'https?://\S+', '<url>', text)
    for path, name in ((os.environ.get('MK1_WORK'), '<work>'), (os.environ.get('MK1_WORK') and os.path.realpath(os.environ['MK1_WORK']), '<work>'), (os.environ.get('RUNNER_TEMP'), '<tmp>'), (os.path.expanduser('~'), '~')):
        if path and path != '/': text = text.replace(path, name)
    return text


def build():
    import watch
    w = work(); env = dict(os.environ)
    def room(text):   # the packages (51 GB) are read before this stage and never after it; the shader library, the IPA and the encrypted copies need the space
        if re.search(r'\[\d+/\d+\] iOS shaders', text):
            for p in (w / 'games').glob('*.ns[pz]'): p.unlink(); print(f'  removed {p.name}, which is extracted', flush=True)
    for k, n in (('J', '3'), ('DMSH_PROCS', '3'), ('DM_REWRITE_J', '2')): env.setdefault(k, n)   # workers at a time: the hosted Mac has 3 cores and 7 GB
    began = float((w / 'began').read_text()) if (w / 'began').is_file() else time.time()
    code, why = watch.run([sys.executable, '-u', __file__, 'pack'], w / 'packer.log', w, mask=masked, env=env, deadline=began + 5.5 * 3600, line=room)
    if why:
        with open(w / 'packer.log', 'a', encoding='utf-8') as f: f.write(f'\n[RED] stopped by the watch: {why}\n')
        fail(f'The packer was stopped: {why}')
    raise SystemExit(code if code >= 0 else 128 - code)


def shader_dir(): return work() / f'games/{APP:016X}_build/shader/cache'


def keep_shaders():
    """The shaders translated so far, encrypted, for the next run: more than a hundred thousand may not fit in one job. The packer takes each only when its inputs are the same"""
    import sqlite3
    from tools.build_private_game_ipa import read_artifact_password, write_encrypted_zip
    box, out = work() / 'keep', work() / 'shader-cache'; n = 0
    for d in (box, out): shutil.rmtree(d, ignore_errors=True); d.mkdir()
    for p in (work() / 'games').glob('*.ns[pz]'): p.unlink()   # room; the job ends after this
    for p in sorted(shader_dir().glob('cas-*.db')):
        try:
            db = sqlite3.connect(p); db.execute('PRAGMA wal_checkpoint(TRUNCATE)'); ok = db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'; db.close()
        except sqlite3.Error: ok = False
        if ok and p.stat().st_size > 1 << 20: os.link(p, box / p.name); n += p.stat().st_size
    print(f'Translated shaders to keep: {n / 1e9:.2f} GB')
    if not n: return
    write_encrypted_zip(box, out / 'shaders.zip', read_artifact_password()); shutil.rmtree(box)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f: f.write('keep=true\n')


def load_shaders():
    import pyzipper
    from tools.build_private_game_ipa import read_artifact_password
    p = work() / 'shader-cache/shaders.zip'
    if not p.is_file(): print('No translated shaders from an earlier run.'); return
    try:
        with pyzipper.AESZipFile(p) as z:
            z.setpassword(read_artifact_password()); names = [n for n in z.namelist() if re.fullmatch(r'cas-[\w.-]+\.db', n)]; shader_dir().mkdir(parents=True)
            for n in names: z.extract(n, shader_dir())
        print(f'Translated shaders of an earlier run: {sum(f.stat().st_size for f in shader_dir().iterdir()) / 1e9:.2f} GB')
    except Exception as e: shutil.rmtree(shader_dir(), ignore_errors=True); print(f'::warning::The shaders of the earlier run could not be read ({type(e).__name__}); all are translated again.')
    p.unlink()


def mask(src, dst, hashes=True): Path(dst).write_text(masked(Path(src).read_text(encoding='utf-8', errors='replace').replace('\r', '\n'), hashes), encoding='utf-8')


def verify(path, gate=False):
    with zipfile.ZipFile(path) as z:
        names = z.namelist(); infos = [n for n in names if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        if len(infos) != 1 or len(names) != len(set(names)): fail('Not a sound IPA.')
        if z.testzip(): fail('A file in the IPA is damaged.')
        app = infos[0].removesuffix('Info.plist'); info = plistlib.loads(z.read(infos[0])); inside = {n.removeprefix(app) for n in names}
        bad = [n for n in inside if n == 'romfs.img' or n.startswith('romfs/') or n.lower().endswith((*PACKAGES, '.keys', '.tik', '.nxdlc'))]
        if bad: fail(f'Game files or packages inside the IPA: {sorted(bad)[:5]}')
        if str(info.get('DMTitleID', '')).upper() != f'{APP:016X}': fail('The IPA is another game.')
        if 'romfs.id' not in inside: fail('The IPA does not name its romfs.img (romfs.id).')
        if 'dm/dlc.txt' not in inside: fail('The DLC folder is not switched on (dm/dlc.txt).')
        exe = z.read(app + info['CFBundleExecutable']) if gate else b''
        if gate and not all(x in exe for x in (b'MK1Activation', 'mortal-kombat-1'.encode(), b'MortalKombat1/activation/v1')): fail('The activation gate is not in the app.')
        packed = sorted(int(n[4:-4]) for n in inside if re.fullmatch(r'aoc/\d+\.img', n))
        info_file = work() / 'dlc.json'; want = json.loads(info_file.read_text(encoding='utf-8')) if info_file.is_file() else {'found': 0, 'ready': []}
        if packed != sorted(want['ready']): fail(f'DLC in the IPA {packed}, expected {sorted(want["ready"])}.')
        for i in packed:   # a cut off image would stop the game
            with z.open(f'{app}aoc/{i}.img') as f: magic, start, size, _ = struct.unpack('<8sQQQ', f.read(32))
            if magic != b'DMROMFS1' or start + size != z.getinfo(f'{app}aoc/{i}.img').file_size: fail(f'DLC {i} in the IPA is not whole.')
        if not any(n.startswith('msl/') and not n.endswith('/') for n in inside): fail('No shader library in the IPA.')
        summary(f'### IPA\n\n{Path(path).stat().st_size:,} bytes, version {info.get("CFBundleShortVersionString")}, DLC found: {want["found"]}, DLC in the IPA: {len(packed)}, DLC folder: on, activation: {"on" if gate else "off"}\n\nNeeds this romfs.img: `{z.read(app + "romfs.id").decode().strip()}`')


if __name__ == '__main__':
    a = sys.argv[1:] or ['']
    try:
        match a:
            case ['links']: links()
            case ['download']: download()
            case ['space', gb]: space(float(gb))
            case ['unpack']: unpack()
            case ['packages']: packages()
            case ['convert']: convert()
            case ['survey']: survey()
            case ['allocator']: allocator()
            case ['profile', path]: profile(path)
            case ['dlc']: dlc()
            case ['nxdlc']: nxdlc()
            case ['preflight']: preflight()
            case ['build']: build()
            case ['pack']: pack()
            case ['keep-shaders']: keep_shaders()
            case ['load-shaders']: load_shaders()
            case ['mask', src, dst]: mask(src, dst)
            case ['verify', path]: verify(path)
            case ['verify', path, '--activation']: verify(path, True)
            case _: raise SystemExit(__doc__)
    except BrokenPipeError: pass
