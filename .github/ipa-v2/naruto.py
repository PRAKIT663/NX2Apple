"""Storm 4 profile for the V2 builder, applied after the pinned Naruto overlay."""
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import zipfile

from builder import Profile, HEIGHTS, once

TITLE = '01006CF00CF60000'


def read(env):
    p = Profile.read(env)
    if p.title != TITLE:
        raise ValueError('This adapter requires the Storm 4 European base game')
    height = '0' if p.low and env.get('HEIGHT', 'auto') == 'auto' else p.height
    return p, height


def configure(engine, tmp, p, height):
    import gl_probe
    gl_probe.apply(engine)
    table = engine / 'dm/games/settings.tsv'
    text = once(table.read_text(), '540=540p,720=720p,-1=', '540=540p,720=720p,1080=1080p,-1=')
    defaults = {'DM_NARUTO_OUTPUT': height, 'DM_SHOW_FPS': str(int(p.fps)), 'DM_METAL_HUD': '0'}
    if p.low:
        defaults.update(DM_OPMODE='0', DM_FRAMEGEN='0', DM_HDR='0', DM_PRESENT_UPSCALE='off')
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        fields = line.split('\t')
        if fields[0] in defaults:
            fields[3] = defaults.pop(fields[0])
            lines[i] = '\t'.join(fields)
    if defaults:
        raise ValueError('Naruto launcher settings changed')
    table.write_text(''.join(lines))
    if p.capture:
        main = engine / 'dm/ios/Sources/main.m'
        anchor = '    chdir(doc.fileSystemRepresentation);'
        main.write_text(once(main.read_text(), anchor, anchor + '''
    [[NSFileManager defaultManager] createDirectoryAtPath:[doc stringByAppendingPathComponent:@"CapturedGL"]
        withIntermediateDirectories:YES attributes:nil error:nil];'''))
    (tmp / 'v2.env').write_text(''.join(f'{k}={v}\n' for k, v in p.switches().items()))
    print(f'Storm 4 V2 | output {height} (0 = adaptive) | memory saver {p.low} | texture {p.texture}')


def build(tmp, p):
    args = [sys.executable, '-u', 'scripts/build_ipa_from_nsp.py', tmp/'GameFiles',
            '-k', tmp/'nxnative/prod.keys', '-o', tmp/'NxNative.ipa', '--keep-extracted',
            '--romfs', 'separate', '--allow-other-metal', '--env-file', tmp/'v2.env', *p.args()]
    # Print only known stage names, never download addresses or raw packer output.
    stages = ['game profile', 'Extracting', 'Building', 'shaders ready', 'Naruto UI capture',
              'gl_shaders.py', 'Xcode', 'IPA created', 'No space left on device',
              'not enough free space', 'Naruto UI', 'Traceback', 'BuildError', 'full 387-stage UI manifest',
              'mac_host_build.log', 'gl_capture.log', 'gl_shaders.log', 'ipa.log',
              'Missing Naruto iOS draw shader outputs', 'Missing translated Naruto',
              'GL shader capture', 'Apple silicon', 'No Metal device', 'nvn_queue.inc',
              'nvn_mtl.m', 'undefined symbols', 'No such file', 'fatal error',
              'DM_ENV_FILE', 'less than 5 GB', 'not enough', 'xcodebuild', 'glslang']
    with (tmp/'packer.log').open('wb') as log:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            for line in proc.stdout:
                log.write(line)
                for match in re.findall(rb'captured only [0-9]{1,4} run-time shaders|[0-9]{1,4} of [0-9]{1,4} shaders ready|Mac host \(exit -?[0-9]{1,3}\)|[0-9]{1,4} captured Naruto UI shader stages missing|(?:nvn_queue.inc|nvn_mtl.m|hle_gl.m|build_ipa_from_nsp.py):[0-9]{1,5}', line):
                    print('Stage |', match.decode(), flush=True)
                for stage in stages[:]:
                    if stage.lower().encode() in line.lower():
                        print('Packer marker |', stage, flush=True)
                        stages.remove(stage)
    if proc.returncode:
        raise RuntimeError('Packer failed. See the encrypted build log.')


def verify(tmp, p, height):
    image = Path((tmp/'naruto-romfs.path').read_text()).resolve()
    if not image.is_relative_to((tmp/'GameFiles').resolve()) or not image.stat().st_size:
        raise ValueError('Invalid RomFS path')
    with zipfile.ZipFile(tmp/'NxNative.ipa') as z:
        root, = [n[:-10] for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n)]
        menu = json.loads(z.read(root+'dm/launcher.json'))
        rows = {row['env']: row for row in menu['settings']}
        output = rows['DM_NARUTO_OUTPUT']
        if output['default'] != height or set(dict(output['options'])) != {'0', '-1', *HEIGHTS}:
            raise ValueError('Unexpected Naruto resolution menu')
        env = z.read(root+'dm/env.txt').decode().splitlines()
        if not all(f'{k}={v}' in env for k, v in p.switches().items()):
            raise ValueError('Missing V2 device switches')
        info = plistlib.loads(z.read(root+'Info.plist'))
        data = dict(minimum_os=info.get('MinimumOSVersion'), output_default=height,
                    image_bytes=image.stat().st_size, ui_shaders=True)
        (tmp/'verified.json').write_text(json.dumps(data))
        print('Verified V2 output choices and device switches. Minimum iOS', data['minimum_os'])


if __name__ == '__main__':
    profile, height = read(os.environ)
    tmp = Path(os.environ['RUNNER_TEMP']).resolve()
    if sys.argv[1] == 'configure':
        configure(Path(sys.argv[2]), tmp, profile, height)
    elif sys.argv[1] == 'build':
        build(tmp, profile)
    elif sys.argv[1] == 'verify':
        verify(tmp, profile, height)
    else:
        raise ValueError('Unknown stage')
