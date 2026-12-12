"""V2 adapter for the pinned iOS packer. Run in a disposable checkout only."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SMASH = '01006A800016E000'
OLDER = 'iPhone 13 - 15 / 15 Plus (BC fallback)'
NEWER = 'iPhone 15 Pro or newer (standard)'
HEIGHTS = ('480', '540', '720', '1080')


def pick(value, options):
    if value not in options:
        raise ValueError('Unsupported workflow option')
    return value


@dataclass(frozen=True)
class Profile:
    title: str
    device: str
    height: str
    low: bool
    texture: str
    capture: bool
    fps: bool
    compact: bool

    @classmethod
    def read(cls, env):
        title = env.get('TITLE', SMASH).strip().upper()
        if title and not re.fullmatch('[0-9A-F]{16}', title):
            raise ValueError('Provide a 16 digit hexadecimal base title ID or leave it blank')
        device = pick(env.get('DEVICE', OLDER), (OLDER, NEWER))
        mode = pick(env.get('MEMORY', 'auto'), ('auto', 'on', 'off'))
        low = device == OLDER if mode == 'auto' else mode == 'on'
        height = pick(env.get('HEIGHT', 'auto'), ('auto', *HEIGHTS))
        if height == 'auto':
            height = '540' if low else '720'
        def flag(key, default='false'):
            return pick(env.get(key, default), ('true', 'false')) == 'true'
        return cls(title, device, height, low, pick(env.get('TEXTURES', 'auto'),
                   ('auto', 'bc1', 'rgba')), flag('CAPTURE'), flag('FPS', 'true'), flag('COMPACT'))

    def switches(self):
        # Let Metal detect BC support, even after moving the app between devices.
        opts = {'DM_NO_BC_ASTC': {'auto': 'all', 'bc1': 'bc1', 'rgba': '0'}[self.texture]}
        if self.low:
            opts['DM_NVN_UPLOAD_SRC_MB'] = '32'
        if self.capture:
            opts['DM_NVN_SHDUMP'] = 'MissingNVN'
            opts['DM_GL_CAPTURE'] = 'CapturedGL'
        return opts

    def args(self):
        args = ['--show-fps' if self.fps else '--no-show-fps']
        if self.title:
            args += ['--title-id', self.title]
        if self.compact:
            args += ['--gpu', 'none']
        return args


def once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('Pinned engine contract changed: ' + old[:55])
    return text.replace(old, new)


def configure(engine, tmp, profile):
    # Change launcher defaults, leaving the controls editable on the phone.
    patches = [ROOT / 'tools/smash-output.patch']
    if profile.title == SMASH:
        patches.append(ROOT / 'tools/smash-handheld.patch')
    for flags in (['--check'], []):
        subprocess.run(['git', 'apply', *flags, *patches], cwd=engine, check=True)
    table = engine / 'dm/games/settings.tsv'
    lines = table.read_text().splitlines(keepends=True)
    defaults = {'DM_SMASH_OUTPUT_HEIGHT': profile.height}
    if profile.low:
        defaults.update(DM_OPMODE='0', DM_FRAMEGEN='0', DM_HDR='0', DM_PRESENT_UPSCALE='off')
    for i, line in enumerate(lines):
        fields = line.split('\t')
        if fields[0] in defaults:
            fields[3] = defaults.pop(fields[0])
            lines[i] = '\t'.join(fields)
    if defaults:
        raise RuntimeError('Missing launcher settings')
    table.write_text(''.join(lines))
    front = engine / 'dm/ios/Sources/front_ios.m'
    source = once(front.read_text(), 'choice ? atoi(choice) : 540;', f'choice ? atoi(choice) : {profile.height};')
    front.write_text(once(source, 'height = 540;', f'height = {profile.height};'))
    if profile.capture:
        main = engine / 'dm/ios/Sources/main.m'
        anchor = '    chdir(doc.fileSystemRepresentation);'
        main.write_text(once(main.read_text(), anchor, anchor + '''
    [[NSFileManager defaultManager] createDirectoryAtPath:[doc stringByAppendingPathComponent:@"CapturedGL"]
        withIntermediateDirectories:YES attributes:nil error:nil];'''))
    (tmp / 'v2.env').write_text(''.join(f'{k}={v}\n' for k, v in profile.switches().items()))
    packer = engine / 'scripts/build_ipa_from_nsp.py'
    code = packer.read_text()
    if profile.title == SMASH:
        anchor = '    game = dirs[pkg_ver]\n'
        code = once(code, anchor, anchor + """    if app != 0x01006A800016E000 or game.name != 'v2031616':
        raise BuildError('Expected Smash Ultimate with update 13.0.5')
    subprocess.run([sys.executable, os.environ['V2_PATCHER'], str(game / 'RomFS.img'),
                    str(Path(os.environ['RUNNER_TEMP']) / 'nxnative/patch.zip')], check=True)
""")
    # Record the actual selected image, including any defaults packed by upstream.
    guard = '    if not prepare_xcode and free_gb(out_ipa.parent) < 5:'
    code = once(code, guard, """    temp = Path(os.environ['RUNNER_TEMP']).resolve()
    staged = temp / 'GameFiles'
    image = Path(str(romfs)).resolve()
    if (nsp_dir != staged or staged.is_symlink() or not image.is_file()
            or not image.is_relative_to(temp / 'v2-work')):
        raise BuildError('Expected staged inputs and an external image in v2-work')
    (temp / 'image.path').write_text(str(image))
    for package in staged.iterdir():
        if package.is_file() and package.suffix.lower() in {'.nsp', '.xci', '.nsz', '.xcz'}:
            package.unlink()
    say(f'Before IPA packaging: {free_gb(out_ipa.parent):.1f} GB available')
""" + guard)
    compile(code, str(packer), 'exec')
    packer.write_text(code)


def verify(engine, tmp, profile, image):
    sys.path.insert(0, str(engine / 'dm/tools'))
    import romfs_image
    with zipfile.ZipFile(tmp / 'NxNative.ipa') as z:
        roots = [n[:-len('Info.plist')] for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        if len(roots) != 1 or z.testzip() is not None:
            raise ValueError('Invalid IPA')
        root, = roots
        info = plistlib.loads(z.read(root + 'Info.plist'))
        if z.getinfo(root + info['CFBundleExecutable']).file_size == 0 or root+'romfs.img' in z.namelist():
            raise ValueError('Empty binary or unexpected bundled image')
        identity = z.read(root + 'romfs.id').decode()
        if not romfs_image.same_identity(identity, romfs_image.identity(image)):
            raise ValueError('IPA and RomFS identity mismatch')
        if profile.title and romfs_image.parse_identity(identity)['title'].upper() != profile.title:
            raise ValueError('Unexpected title')
        env = z.read(root + 'dm/env.txt').decode().splitlines()
        if not all(f'{k}={v}' in env for k, v in profile.switches().items()):
            raise ValueError('Missing device configuration')
        rows = json.loads(z.read(root + 'dm/launcher.json'))['settings']
        values = {row['env']: row['default'] for row in rows}
        if values.get('DM_SMASH_OUTPUT_HEIGHT') != profile.height:
            raise ValueError('Missing output height')
        if profile.low and values.get('DM_OPMODE') != '0':
            raise ValueError('Handheld default missing')
        return {'identity': identity.strip(), 'minimum_os': info.get('MinimumOSVersion'),
                'ipa_bytes': (tmp/'NxNative.ipa').stat().st_size, 'image_bytes': image.stat().st_size}


def encrypt(source, dest, member, password):
    import pyzipper
    if not password or not source.is_file() or source.stat().st_size == 0:
        raise ValueError('Missing archive input or password')
    if shutil.disk_usage(dest.parent).free < source.stat().st_size + (256 << 20):
        raise RuntimeError('Not enough disk for encrypted output')
    part = dest.with_suffix('.partial')
    with pyzipper.AESZipFile(part, 'w', compression=pyzipper.ZIP_STORED, allowZip64=True) as z:
        z.setpassword(password)
        z.setencryption(pyzipper.WZ_AES, nbits=256)
        z.write(source, member)
    with pyzipper.AESZipFile(part) as z:
        z.setpassword(password)
        entry = z.getinfo(member)
        if (z.namelist() != [member] or not entry.flag_bits & 1 or entry.wz_aes_strength != 3
                or entry.file_size != source.stat().st_size or z.testzip() is not None):
            raise ValueError('Encrypted output failed verification')
    part.replace(dest)


def build(engine, tmp, profile):
    cmd = [sys.executable, '-u', 'scripts/build_ipa_from_nsp.py', tmp/'GameFiles',
           '-k', tmp/'nxnative/prod.keys', '-o', tmp/'NxNative.ipa', '--keep-extracted',
           '--romfs', 'separate', '--work-dir', tmp/'v2-work', '--allow-other-metal',
           '--env-file', tmp/'v2.env', *profile.args()]
    # Never stream raw tool logs into public Actions output.
    with (tmp/'packer.log').open('wb') as log:
        result = subprocess.run(cmd, cwd=engine, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, 'V2_PATCHER': str(ROOT/'tools/apply_smash_thai.py')})
    if result.returncode:
        raise RuntimeError('Packer failed. Check the encrypted logs.')
    image = Path((tmp/'image.path').read_text()).resolve()
    if not image.is_relative_to(tmp/'v2-work'):
        raise ValueError('Unexpected image location')
    report = verify(engine, tmp, profile, image)
    image.rename(tmp/'romfs.img')
    shutil.rmtree(tmp/'v2-work')
    (tmp/'verified.json').write_text(json.dumps(report))


def report(tmp, profile):
    data = {'profile': asdict(profile), 'switches': profile.switches(),
            'status': os.environ.get('JOB_STATUS'), 'run': os.environ.get('GITHUB_RUN_ID'),
            'revision': os.environ.get('GITHUB_SHA'), 'free_bytes': shutil.disk_usage(tmp).free}
    if (tmp/'verified.json').exists():
        data.update(json.loads((tmp/'verified.json').read_text()))
    if (tmp/'packer.log').exists():
        with (tmp/'packer.log').open(errors='replace') as log:
            for line in log:
                match = re.search(r'([\d,]+) of ([\d,]+) shaders ready', line)
                if match:
                    data['shaders_ready'], data['shaders_total'] = [int(x.replace(',', '')) for x in match.groups()]
    (tmp/'diagnostics.json').write_text(json.dumps(data, indent=2) + '\n')


def main():
    stage = sys.argv[1]
    tmp = Path(os.environ['RUNNER_TEMP']).resolve()
    engine = Path.cwd()
    profile = Profile.read(os.environ)
    if stage == 'configure':
        configure(engine, tmp, profile)
        if os.environ.get('GITHUB_ENV'):
            with open(os.environ['GITHUB_ENV'], 'a') as export:
                print('TITLE=' + profile.title, file=export)
        print(json.dumps(asdict(profile)))
    elif stage == 'build':
        build(engine, tmp, profile)
    elif stage == 'pack':
        for name, member, tag in [('NxNative.ipa', 'NxNative.ipa', 'IPA'), ('romfs.img', 'romfs.img', 'GameData')]:
            encrypt(tmp/name, tmp/f'V2-{tag}.zip', member, os.environ['ZIP_PASSWORD'].encode())
    elif stage == 'report':
        report(tmp, profile)
        for name, tag in [('diagnostics.json', 'Diagnostics'), ('packer.log', 'Build-Logs')]:
            if (tmp/name).exists() and (tmp/name).stat().st_size:
                encrypt(tmp/name, tmp/f'V2-{tag}.zip', name, os.environ['ZIP_PASSWORD'].encode())
    else:
        raise ValueError('Unknown stage')


if __name__ == '__main__':
    main()
