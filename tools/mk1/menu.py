#!/usr/bin/env python3
"""menu.py <prepare.py> <resolution> <fps cap>: the Thai menu, resolution and FPS rows of the Storm builds in the engine in the current folder, without their activation gate, and the rows' first values.

Two frame rate rows exist, and a game gets one of them. DM_FPS_TARGET is for a profile with fps_target: the host writes the chosen rate into Unreal itself, so the game steps by it and keeps its speed;
that one starts at the wanted rate. DM_FPS only shows fewer of the game's frames, and a game that steps a fixed time per frame runs slower with it; it is offered when the profile has no fps_target,
and starts at Automatic whatever was asked for."""
import sys
from pathlib import Path


def rows(table, resolution, fps):
    lines = table.read_text(encoding='utf-8').splitlines(keepends=True)
    def row(name):
        i, = [i for i, l in enumerate(lines) if l.startswith(name + '\t')]
        return i, lines[i].split('\t')
    i, f = row('DM_NARUTO_OUTPUT'); options = f[2].split(',')
    if [o.split('=')[0] for o in options] != ['0', '480', '540', '720', '-1']: raise SystemExit('::error::Unexpected resolution choices in the menu patch.')
    options.insert(4, '1080=1080p'); options[0] = '0=อัตโนมัติ (ตามรุ่นเครื่อง)'; f[2], f[3] = ','.join(options), {'native': '-1', 'auto': '0'}.get(resolution, resolution); f[7] = 'อัตโนมัติ: iPhone 13 ถึง 15 Plus ใช้ 480p, iPhone 15 Pro ขึ้นไปใช้ 540p และลดเป็น 480p เมื่อเครื่องร้อนหรือเปิดโหมดประหยัดพลังงาน'
    if f[3] not in {o.split('=')[0] for o in options}: raise SystemExit(f'::error::Unknown resolution {resolution}.')
    lines[i] = '\t'.join(f)
    i, f = row('DM_FPS')
    if [o.split('=')[0] for o in f[2].split(',')] != ['0', '30', '60']: raise SystemExit('::error::Unexpected FPS choices in the menu patch.')
    if fps not in ('auto', '30', '60'): raise SystemExit(f'::error::Unknown frame rate {fps}.')
    f[3], f[4], f[7] = '0', f[4] + '&DM_GAME_FPS_TARGET==0', 'เกมนี้ยังปรับจังหวะตามเฟรมเรตไม่ได้ เลือก 30 อาจทำให้เกมช้าลง'; lines[i] = '\t'.join(f)
    i, f = row('DM_FPS_TARGET')
    if f[3] != 'DM_GAME_FPS_TARGET' or 'DM_GAME_FPS_TARGET!=0' not in f[4]: raise SystemExit('::error::The engine\'s frame rate row has changed.')
    if fps != 'auto': f[3] = fps
    f[7] = 'เฟรมจริงทั้งหมด ไม่ใช้เฟรมปลอม'; lines[i] = '\t'.join(f)
    table.write_text(''.join(lines), encoding='utf-8')


def main(tool, resolution, fps):
    tool = Path(tool).resolve(); text = tool.read_text(encoding='utf-8'); cut = '# Compile the gate'
    if text.count(cut) != 1: raise SystemExit('::error::The menu patch is not the pinned one.')
    text = text.split(cut)[0]; assert 'NRActivate' not in text
    sys.argv = [str(tool), str(Path.cwd())]
    exec(compile(text, str(tool), 'exec'), {'__file__': str(tool), '__name__': '__main__'})
    rows(Path('dm/games/settings.tsv'), resolution, fps)


if __name__ == '__main__': main(*sys.argv[1:4])
