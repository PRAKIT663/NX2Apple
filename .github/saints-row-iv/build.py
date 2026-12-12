"""Saints Row IV adapter for the two pinned nxnative packers."""
import os
from pathlib import Path
import re
import sys
from vpp import Programs

sys.path.insert(0, str(Path.cwd() / 'scripts'))
import build_ipa_from_nsp as nx
from romfs import Image

original = nx.split_shaders


def probe(work, env, g, rom, dump):
    host = work / 'tools/dmhost'
    patched = work / ('patched_' + rom.parent.name)
    if not host.is_file() or not patched.is_dir():
        print('SRIV: no Mac probe executable for this version')
        return
    root = work / 'tmp/sr4-probe'
    for name in ('save', 'temp', 'msl'):
        (root / name).mkdir(parents=True, exist_ok=True)
    log = root / 'boot.log'
    capture = dict(env, DM_ROMFS=str(rom), DM_SAVE=str(root / 'save'), DM_TEMP=str(root / 'temp'),
                   DM_MSL_DIR=str(root / 'msl'), DM_NVN_SHMAP=str(nx.capture_shmap(g, root)),
                   DM_NVN_SHDUMP=str(dump), DM_ALIAS_SIZE=g.get('mem_alias'),
                   DM_NVN_COUNT='1', DM_FS='1')
    rc = nx.boot_mac(host, patched, capture, root, log, 45, group=True)
    trace = log.read_text(errors='replace')
    frames = re.findall(r'\[nvn\] frame (\d+)', trace)
    print('SRIV Mac probe: exit', rc, 'nnMain', '>>> nnMain' in trace,
          'last frame', frames[-1:] or 'none', 'crash', 'CRASH sig=' in trace)
    for line in [s for s in trace.splitlines() if re.search(r'CRASH sig=|UNIMPL |\[RED\]|FATAL|Assertion failed', s)
                 and not re.search(r'is not in the shader map|secret|key|token|password|https?://', s, re.I)][-8:]:
        print('SRIV probe:', re.sub(r'[^a-zA-Z0-9 ,.=_+()\[\]-]', '_', line[:180]))


def split(py, repo, roms, mains, pkg, env, logs, g, *args, **kwargs):
    if g.id != '01008D100D43E000' or len(roms) != 1 or not Path(roms[0]).is_file():
        raise nx.BuildError('Expected one Saints Row IV RomFS image')
    work = Path(env['DM_ROOT'])
    rom = Path(roms[0])
    os.environ['DM_GAME'] = g.id
    import shader_split
    dest, dump = work / 'sr4-stages', work / 'sr4-dump'
    dest.mkdir(exist_ok=True)
    dump.mkdir(exist_ok=True)
    probe(work, env, g, rom, dump)
    programs = Programs(shader_split, dest)
    programs.read_capture(dump)
    print('SRIV validated Mac shader captures:', len(programs.stages))
    programs.image(rom, Image(rom))
    return original(py, repo, roms, mains, pkg, dict(env, DM_GLSLC_CAPTURE=str(dest)),
                    logs, g, *args, **kwargs)


if __name__ == '__main__':
    nx.split_shaders = split
    sys.exit(nx.cli(sys.argv[1:]))
