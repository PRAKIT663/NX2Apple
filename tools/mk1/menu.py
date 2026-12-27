#!/usr/bin/env python3
"""menu.py <prepare.py> <resolution> <fps cap>: the Thai menu, resolution and FPS rows of the Storm builds in the engine in the current folder, without their activation gate, and the rows' first values."""
import sys
from pathlib import Path


def rows(table, resolution, fps):
    lines = table.read_text(encoding='utf-8').splitlines(keepends=True)
    def row(name):
        i, = [i for i, l in enumerate(lines) if l.startswith(name + '\t')]
        return i, lines[i].split('\t')
    i, f = row('DM_NARUTO_OUTPUT'); options = f[2].split(',')
    if [o.split('=')[0] for o in options] != ['0', '480', '540', '720', '-1']: raise SystemExit('::error::Unexpected resolution choices in the menu patch.')
    options.insert(4, '1080=1080p'); f[2], f[3] = ','.join(options), {'native': '-1'}.get(resolution, resolution)
    if f[3] not in {o.split('=')[0] for o in options}: raise SystemExit(f'::error::Unknown resolution {resolution}.')
    lines[i] = '\t'.join(f)
    i, f = row('DM_FPS')
    if [o.split('=')[0] for o in f[2].split(',')] != ['0', '30', '60']: raise SystemExit('::error::Unexpected FPS choices in the menu patch.')
    f[3] = {'auto': '0', '30': '30', '60': '60'}[fps]; lines[i] = '\t'.join(f)
    table.write_text(''.join(lines), encoding='utf-8')


def main(tool, resolution, fps):
    tool = Path(tool).resolve(); text = tool.read_text(encoding='utf-8'); cut = '# Compile the gate'
    if text.count(cut) != 1: raise SystemExit('::error::The menu patch is not the pinned one.')
    text = text.split(cut)[0]; assert 'NRActivate' not in text
    sys.argv = [str(tool), str(Path.cwd())]
    exec(compile(text, str(tool), 'exec'), {'__file__': str(tool), '__name__': '__main__'})
    rows(Path('dm/games/settings.tsv'), resolution, fps)


if __name__ == '__main__': main(*sys.argv[1:4])
