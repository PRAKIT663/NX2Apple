"""Install CueProbe phase 0. Usage: install.py engine <engine dir> | install.py workflow <repository root>"""
import sys
from pathlib import Path
here = Path(__file__).resolve().parent
mode, base = sys.argv[1], Path(sys.argv[2]).resolve()

def edit(path, pairs):
    s = path.read_text()
    for old, new in pairs:
        if new in s: continue
        if s.count(old) != 1: raise SystemExit(f'{path.name}: expected one match of {old[:60]!r}, found {s.count(old)}')
        s = s.replace(old, new)
    path.write_text(s)

if mode == 'engine':
    fs = base / 'dm/host/hle_fs.c'
    header = fs.with_name('cue_probe.h')
    content = (here / 'cue_probe.h').read_bytes()
    if header.exists() and header.read_bytes() != content: raise SystemExit('cue_probe.h conflict')
    header.write_bytes(content)
    edit(fs, [
        ('#include <fcntl.h>\n', '#include <fcntl.h>\n#include "cue_probe.h"\n'),
        ('        *out = FH_OUT(IMG_HANDLE(mi, k));\n',
         '        *out = FH_OUT(IMG_HANDLE(mi, k));\n        cue_probe_open(path, IMG_HANDLE(mi, k));\n'),
        ('    *out = got;\n    if (g_fslog) {', '    *out = got;\n    if (IMG_H(h)) cue_probe_read(h, off, got);\n    if (g_fslog) {'),
    ])
    print('CueProbe installed in hle_fs.c')
else:
    raise SystemExit('engine only')
