#!/usr/bin/env python3
"""Disassemble the code around crash addresses of an NSO module (main, sdk, subsdk0) from an extracted ExeFS.

The engine's crash log names addresses as <module>+<offset> (offset from the module's load base, where the
NSO's .text starts at memory offset 0). This reads the NSO, rebuilds its memory image and writes, for each
requested address, the whole function around it as ARM64 assembly with string and call annotations.
Only code windows go in the report, never the whole module, so it stays small enough to read and share.

    python3 tools/crash_report.py <ExeFS dir> <report.txt> main+0xf60854 sdk+0x50ac50 ...
"""
import struct
import sys
from pathlib import Path

try:
    import lz4.block as _lz4
except ImportError:   # the workflow installs lz4; this keeps the script testable without it
    _lz4 = None


def lz4_block(data, size):
    if _lz4 is not None:
        return _lz4.decompress(data, uncompressed_size=size)
    out = bytearray()
    i = 0
    while i < len(data):
        token = data[i]
        i += 1
        n = token >> 4
        if n == 15:
            while True:
                b = data[i]
                i += 1
                n += b
                if b != 255:
                    break
        out += data[i:i + n]
        i += n
        if i >= len(data):
            break
        off = data[i] | data[i + 1] << 8
        i += 2
        m = token & 15
        if m == 15:
            while True:
                b = data[i]
                i += 1
                m += b
                if b != 255:
                    break
        m += 4
        for _ in range(m):
            out.append(out[-off])
    if len(out) != size:
        raise ValueError(f"LZ4 size mismatch: {len(out)} != {size}")
    return bytes(out)


class Nso:
    def __init__(self, path):
        d = Path(path).read_bytes()
        if d[:4] != b"NSO0":
            raise ValueError(f"{path}: not an NSO")
        flags = struct.unpack_from("<I", d, 0x0C)[0]
        self.module_id = d[0x40:0x60].hex()
        self.segments = []   # (name, memory offset, bytes)
        for i, name in enumerate(("text", "rodata", "data")):
            file_off, mem_off, size = struct.unpack_from("<III", d, 0x10 + 0x10 * i)
            comp = struct.unpack_from("<I", d, 0x60 + 4 * i)[0]
            raw = d[file_off:file_off + (comp if flags >> i & 1 else size)]
            seg = lz4_block(raw, size) if flags >> i & 1 else raw
            self.segments.append((name, mem_off, seg))

    def read(self, off, n):
        for _, base, seg in self.segments:
            if base <= off < base + len(seg):
                return seg[off - base:off - base + n]
        return b""

    def segment(self, off):
        for name, base, seg in self.segments:
            if base <= off < base + len(seg):
                return name
        return None

    def cstring(self, off, limit=80):
        raw = self.read(off, limit)
        end = raw.find(b"\0")
        if end < 1:
            return None
        text = raw[:end]
        if all(32 <= c < 127 or c in (9, 10) for c in text) and len(text) >= 3:
            return text.decode("ascii")
        return None


def function_start(nso, off, max_back=0x4000):
    """Walk back to a likely entry: the instruction after a `ret` / unconditional `b`, or a frame setup."""
    text = nso.read(max(0, off - max_back), min(off, max_back) + 4)
    base = max(0, off - max_back)
    i = len(text) - 4
    best = None
    while i >= 0:
        w = struct.unpack_from("<I", text, i)[0]
        if i + 4 <= len(text) - 4 and (w == 0xD65F03C0 or w >> 26 == 0b000101):   # ret / b imm
            best = base + i + 4
            break
        i -= 4
    return best if best is not None else base


def report(exefs, targets, out):
    try:
        import capstone
    except ImportError:
        raise SystemExit("capstone is required: pip install 'capstone>=5,<6'")
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    md.detail = False
    mods = {}
    lines = []
    for spec in targets:
        mod, _, hexoff = spec.partition("+")
        off = int(hexoff, 16)
        if mod not in mods:
            p = Path(exefs) / mod
            mods[mod] = Nso(p) if p.is_file() else None
            if mods[mod]:
                lines.append(f"# module {mod}: id {mods[mod].module_id}, segments " +
                             ", ".join(f"{n} 0x{b:x}+0x{len(s):x}" for n, b, s in mods[mod].segments))
        nso = mods[mod]
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"== {spec}")
        if nso is None:
            lines.append(f"module {mod} not found in {exefs}")
            continue
        if nso.segment(off) != "text":
            lines.append(f"address is in {nso.segment(off)}, not in code")
            continue
        start = function_start(nso, off)
        end = off + 0xC0
        code = nso.read(start, end - start)
        lines.append(f"function guess: {mod}+0x{start:x} .. , shown to +0x{end:x}")
        adrp = {}
        for ins in md.disasm(code, start):
            a = ins.address
            note = ""
            if ins.mnemonic == "adrp":
                reg, imm = ins.op_str.split(", #")
                adrp[reg] = int(imm, 0)
            elif ins.mnemonic == "add" and ", #" in ins.op_str:
                parts = [x.strip() for x in ins.op_str.split(",")]
                if len(parts) == 3 and parts[1] in adrp and parts[2].startswith("#"):
                    tgt = adrp[parts[1]] + int(parts[2][1:], 0)
                    s = nso.cstring(tgt)
                    note = f"  ; -> {mod}+0x{tgt:x}" + (f' "{s}"' if s else f" ({nso.segment(tgt)})")
            elif ins.mnemonic in ("bl", "b") and ins.op_str.startswith("#"):
                note = f"  ; {ins.mnemonic} {mod}+{ins.op_str[1:]}"
            mark = "  <== CRASH" if a == off else ""
            lines.append(f"{mod}+0x{a:07x}: {ins.mnemonic:8s}{ins.op_str}{note}{mark}")
    Path(out).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    report(sys.argv[1], sys.argv[3:], sys.argv[2])
