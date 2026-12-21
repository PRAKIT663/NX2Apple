#!/usr/bin/env python3
"""Connections EU voice survey (CueProbe phase 0), run on the build runner after the IPA is packed.

Reads only metadata of the game's own RomFS image: the CRI CPK table of contents of every sound.cpk,
and inside each voice bank (v_*.xfbin) the ADX2 ACB cue tables and the AWB (AFS2) entry table.
Prints names, counts, offsets and sizes; never audio or text. Writes cue_map.tsv (bank, language,
cpk, cue id, cue name, byte range in the cpk) only for cues whose waveform is resolved exactly
(a cue that names one waveform, directly or through a synth / sequence with exactly one waveform);
the rest are counted as unresolved, never guessed.
Usage: survey.py <romfs.img> <dm/tools dir> <out dir>"""
import struct, sys, collections
from pathlib import Path

img_path, tools, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, tools)
import romfs_image  # noqa: E402

def utf_decrypt(b):
    m, t, o = 0x655f, 0x4115, bytearray(b)
    for i in range(len(o)):
        o[i] ^= m & 0xff; m = (m * t) & 0xffffffff
    return bytes(o)

def utf(buf, at=0):
    """CRI @UTF table at buf[at:]: (name, [row dicts]). Big-endian; offsets relative to at + 8."""
    if buf[at:at + 4] != b'@UTF':
        raise ValueError('no @UTF')
    size, = struct.unpack_from('>I', buf, at + 4)
    t = buf[at:at + 8 + size]
    rows_off = struct.unpack_from('>I', t, 8)[0]
    if rows_off > size: rows_off &= 0xffff
    str_off, data_off, name_off = struct.unpack_from('>III', t, 12)
    ncol, rowlen, nrow = struct.unpack_from('>HHI', t, 24)
    def s(o):
        o += 8 + str_off; e = t.index(b'\0', o); return t[o:e].decode('utf8', 'replace')
    def val(kind, p):
        fmt = {0: '>B', 1: '>b', 2: '>H', 3: '>h', 4: '>I', 5: '>i', 6: '>Q', 7: '>q', 8: '>f', 9: '>d'}
        if kind in fmt: return struct.unpack_from(fmt[kind], t, p)[0], struct.calcsize(fmt[kind])
        if kind == 0xA: return s(struct.unpack_from('>I', t, p)[0]), 4
        if kind == 0xB:
            o, n = struct.unpack_from('>II', t, p); o += 8 + data_off
            return t[o:o + n], 8
        raise ValueError(f'type {kind:#x}')
    cols, p = [], 32
    for _ in range(ncol):
        flags = t[p]; name = s(struct.unpack_from('>I', t, p + 1)[0]); p += 5
        st, kind = flags & 0xF0, flags & 0x0F
        const = None
        if st in (0x30, 0x70):
            const, n = val(kind, p); p += n
        cols.append((name, st, kind, const))
    rows = []
    for r in range(nrow):
        p = 8 + rows_off + r * rowlen; row = {}
        for name, st, kind, const in cols:
            if st == 0x50:
                row[name], n = val(kind, p); p += n
            elif st in (0x30, 0x70): row[name] = const
            else: row[name] = None
        rows.append(row)
    return s(name_off), rows

def cpk_files(f, base, size):
    f.seek(base); head = f.read(0x800)
    if head[:4] != b'CPK ': return None
    hdr = head[0x10:]
    if hdr[:4] != b'@UTF': hdr = utf_decrypt(hdr)
    _, h = utf(hdr); h = h[0]
    toc_off = h.get('TocOffset'); toc_size = h.get('TocSize')
    if not toc_off: return []
    f.seek(base + toc_off + 0x10); toc = f.read(toc_size)
    if toc[:4] != b'@UTF': toc = utf_decrypt(toc)
    _, rows = utf(toc)
    add = min(toc_off, h.get('ContentOffset') or toc_off)
    out = []
    for r in rows:
        path = ((r.get('DirName') or '') + '/' + (r.get('FileName') or '')).lstrip('/')
        out.append((path, add + r['FileOffset'], r['FileSize'], r.get('ExtractSize') or r['FileSize'], add))
    return out

def afs2(b):
    if b[:4] != b'AFS2': return None
    osz, isz = b[5], b[6]
    n, align = struct.unpack_from('<II', b, 8); align &= 0xffff
    ids = [int.from_bytes(b[16 + i * isz:16 + (i + 1) * isz], 'little') for i in range(n)]
    p = 16 + n * isz
    offs = [int.from_bytes(b[p + i * osz:p + (i + 1) * osz], 'little') for i in range(n + 1)]
    ent = {}
    for i, wid in enumerate(ids):
        a = offs[i]; a = (a + align - 1) // align * align
        ent[wid] = (a, offs[i + 1])
    return ent

def waveforms_of_cue(c, T):
    """Waveform indexes a cue reaches. ReferenceType 1 waveform, 2 synth, 3 sequence."""
    seen, todo, waves = set(), [(c.get('ReferenceType'), c.get('ReferenceIndex'))], []
    while todo:
        kind, idx = todo.pop()
        if (kind, idx) in seen or idx is None: continue
        seen.add((kind, idx))
        if kind == 1: waves.append(idx)
        elif kind == 2:
            items = T['Synth'][idx].get('ReferenceItems') or b''
            for i in range(0, len(items) - 3, 4):
                todo.append(struct.unpack_from('>HH', items, i))
        elif kind == 3:
            tr = T['Sequence'][idx].get('TrackIndex') or b''
            for i in range(0, len(tr) - 1, 2):
                ev = T['Track'][struct.unpack_from('>H', tr, i)[0]].get('EventIndex')
                if ev is None or ev == 0xffff: continue
                cmd = T['TrackEvent'][ev].get('Command') or b''
                p = 0
                while p + 3 <= len(cmd):
                    code, n = struct.unpack_from('>HB', cmd, p); body = cmd[p + 3:p + 3 + n]; p += 3 + n
                    if code == 2000 and n >= 4: todo.append(struct.unpack_from('>HH', body, 0))
                    if code == 0: break
        else: return None
    return waves

idx = romfs_image.read_index(img_path)
cpks = sorted(p for p, (d, _, _) in idx.items() if not d and p.lower().endswith('sound.cpk'))
print(f'RomFS files: {sum(1 for v in idx.values() if not v[0])}; sound.cpk: {cpks}')
exts = collections.Counter(Path(p).suffix.lower() for p, v in idx.items() if not v[0])
print('extensions:', ', '.join(f'{k or "(none)"} {n}' for k, n in exts.most_common(15)))
out.mkdir(parents=True, exist_ok=True)
rows_out, unresolved = [], collections.Counter()
with open(img_path, 'rb') as f:
    for cpk in cpks:
        _, base, size = idx[cpk]
        files = cpk_files(f, base, size)
        if files is None: print(f'{cpk}: not a CPK'); continue
        voice = [x for x in files if '/voice/' in ('/' + x[0].lower())]
        print(f'{cpk}: {len(files)} files, {len(voice)} under Voice/, content base +{files[0][4] if files else 0:#x}')
        for path, off, fsz, xsz, _ in voice:
            f.seek(base + off); data = f.read(fsz)
            magic = data[:4]
            print(f'  {path}  off={off:#x} size={fsz} extract={xsz} magic={magic!r}')
            if xsz != fsz: print('    compressed in the CPK: reads cannot be mapped to cues'); continue
            name = Path(path).name; lang = Path(path).parent.name
            if not name.startswith('v_'): continue
            at = data.find(b'@UTF'); awb_at = data.find(b'AFS2')
            print(f'    first @UTF at +{at:#x}, first AFS2 at +{awb_at:#x}, AFS2 count {data.count(b"AFS2")}')
            if at < 0: continue
            try:
                tname, hdr = utf(data, at); hdr = hdr[0]
                T = {}
                for key, col in (('Cue', 'CueTable'), ('CueName', 'CueNameTable'), ('Waveform', 'WaveformTable'), ('Synth', 'SynthTable'),
                                 ('Sequence', 'SequenceTable'), ('Track', 'TrackTable'), ('TrackEvent', 'TrackEventTable')):
                    b = hdr.get(col)
                    T[key] = utf(b)[1] if b and b[:4] == b'@UTF' else []
                print(f'    ACB "{tname}": cues {len(T["Cue"])}, names {len(T["CueName"])}, waveforms {len(T["Waveform"])}, synths {len(T["Synth"])}, sequences {len(T["Sequence"])}')
                st = collections.Counter(w.get('Streaming') for w in T['Waveform'])
                rt = collections.Counter(c.get('ReferenceType') for c in T['Cue'])
                print(f'    waveform Streaming values {dict(st)}; cue ReferenceType values {dict(rt)}; memory AWB in ACB: {len(hdr.get("AwbFile") or b"")} bytes')
                # The stream AWB: the AFS2 inside this xfbin (outside the ACB). Its entries give byte ranges in the xfbin.
                stream = None
                p = data.find(b'AFS2')
                while p >= 0:
                    if not (at <= p < at + 8 + struct.unpack_from('>I', data, at + 4)[0]):
                        stream = (p, afs2(data[p:])); break
                    p = data.find(b'AFS2', p + 4)
                print(f'    stream AWB: {"at +%#x with %d entries" % (stream[0], len(stream[1])) if stream else "none outside the ACB"}')
                names = {r.get('CueIndex'): r.get('CueName') for r in T['CueName']}
                for ci, c in enumerate(T['Cue']):
                    waves = waveforms_of_cue(c, T)
                    if not waves or len(set(waves)) != 1: unresolved['not exactly one waveform'] += 1; continue
                    w = T['Waveform'][waves[0]]
                    if w.get('Streaming') not in (1, 2) or not stream: unresolved['memory waveform (no read while playing)'] += 1; continue
                    wid = w.get('StreamAwbId', w.get('Id'))
                    if wid not in stream[1]: unresolved['waveform not in the stream AWB'] += 1; continue
                    a, e = stream[1][wid]
                    rows_out.append((name, lang, cpk, str(c.get('CueId')), names.get(ci, ''), off + stream[0] + a, off + stream[0] + e))
            except Exception as ex:  # report the structure we could not read; the build itself is not affected
                print(f'    ACB read failed: {type(ex).__name__}: {ex}')
print(f'cue map rows: {len(rows_out)}; unresolved: {dict(unresolved)}')
# Text files (the other route: translate the game's own message files). Names, sizes, compression and magic only.
print('--- message files ---')
for p, (d, a, b) in sorted(idx.items()):
    if not d and 'message' in p.lower(): print(f'  romfs {p} size={b}')
with open(img_path, 'rb') as f:
    for cpk in sorted(p for p, (d, _, _) in idx.items() if not d and p.lower().endswith('.cpk')):
        _, base, size = idx[cpk]
        try: files = cpk_files(f, base, size) or []
        except Exception as ex: print(f'  {cpk}: TOC not read ({type(ex).__name__})'); continue
        for path, off, fsz, xsz, _ in files:
            if 'message' not in path.lower(): continue
            f.seek(base + off); magic = f.read(4)
            print(f'  {cpk} :: {path} size={fsz} extract={xsz} {"compressed" if xsz != fsz else "stored"} magic={magic!r}')
with open(out / 'cue_map.tsv', 'w', encoding='utf8') as w:
    w.write('bank\tlanguage\tcpk\tcueId\tcueName\tstart\tend\n')
    for r in rows_out: w.write('\t'.join(map(str, r)) + '\n')
