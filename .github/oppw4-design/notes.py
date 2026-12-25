#!/usr/bin/env python3
"""Short disassembly windows of the game's main around its frame pacing and picture size, for the maintainer's own notes. The output is encrypted before it leaves the runner.
Usage: notes.py <folder with the extracted game> <out.txt>"""
import re, struct, sys
from pathlib import Path
import capstone, lz4.block
def nso(b):
    fl = struct.unpack_from("<I", b, 12)[0]; segs = [struct.unpack_from("<III", b, 0x10 + 16 * i) for i in range(3)]; cs = struct.unpack_from("<III", b, 0x60)
    out = bytearray(max(m + s for _, m, s in segs))
    for i, (f, m, s) in enumerate(segs):
        d = b[f:f + (cs[i] if fl >> i & 1 else s)]
        out[m:m + s] = lz4.block.decompress(d, uncompressed_size=s) if fl >> i & 1 else d
    return bytes(out), segs[0][1], segs[0][2]
root = Path(sys.argv[1]); best = None
for f in root.rglob("main"):
    if f.is_file() and f.open("rb").read(4) == b"NSO0" and (best is None or f.stat().st_mtime > best.stat().st_mtime): best = f
if not best: raise SystemExit("no main found")
img, t0, tn = nso(best.read_bytes()); W = struct.unpack_from(f"<{tn // 4}I", img, t0)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); md.skipdata = True
out = open(sys.argv[2], "w"); print("main", len(img), "text", hex(t0), hex(tn), img[0x0:0x8].hex(), file=out)
# names of the PLT stubs
names = {}
try:
    mod = struct.unpack_from("<I", img, 4)[0]; dyn = mod + struct.unpack_from("<i", img, mod + 4)[0]; D = {}
    while True:
        k, v = struct.unpack_from("<QQ", img, dyn); dyn += 16
        if not k: break
        D.setdefault(k, v)
    got = {}
    for a in range(D[23], D[23] + D[2], 24):
        off, info, _ = struct.unpack_from("<QQq", img, a); st = struct.unpack_from("<I", img, D[6] + 24 * (info >> 32))[0]; e = img.index(b"\0", D[5] + st); got[off] = img[D[5] + st:e].decode()
    for i in range(len(W) - 3):
        if W[i] & 0x9f00001f == 0x90000010 and W[i + 1] & 0xffc003ff == 0xf9400211 and W[i + 3] == 0xd61f0220:
            im = ((W[i] >> 5 & 0x7ffff) << 2 | W[i] >> 29 & 3); im -= (im >> 20) << 21; pc = t0 + 4 * i; g = ((pc >> 12) + im << 12) + (W[i + 1] >> 10 & 0xfff) * 8
            if g in got: names[pc] = got[g]
except Exception as x: print("names:", x, file=out)
calls = {}
for i, w in enumerate(W):
    if w >> 26 == 0x25: o = w & 0x3ffffff; o -= (o >> 25) << 26; calls.setdefault(t0 + 4 * (i + o), []).append(t0 + 4 * i)
done = []
def win(a, before, after, why):
    lo, hi = max(t0, a - before), min(t0 + tn, a + after)
    print(f"\n== {why} {a:#x}", file=out)
    if any(l <= lo and hi <= h for l, h in done): print("(shown above)", file=out); return
    done.append((lo, hi))
    for x in md.disasm(img[lo:hi], lo):
        n = ""
        if x.mnemonic in ("bl", "b") and x.op_str.startswith("#"): n = names.get(int(x.op_str[1:], 16), "")
        print(f"{x.address:x}: {x.mnemonic} {x.op_str} {n}{'   <<<' if x.address == a else ''}", file=out)
def start(a):   # the function's first instruction: after the last ret / b / udf before a stack push
    i = (a - t0) // 4
    for j in range(i, max(0, i - 3000), -1):
        if (W[j] & 0xffc003ff == 0xd10003ff or W[j] & 0xffc003e0 == 0xa98003e0 or W[j] & 0xffe00fe0 == 0xf8000fe0) and (W[j - 1] == 0xd65f03c0 or W[j - 1] >> 26 == 5 or W[j - 1] >> 26 == 0x25 or W[j - 1] == 0): return t0 + 4 * j
    return a
P = 0x755828; f0 = start(P); win(P, max(0x200, P - f0), 0x600, "present interval, function " + hex(f0))
for c in calls.get(f0, [])[:12]:
    win(c, 0x300, 0x200, "caller"); g = start(c)
    for c2 in calls.get(g, [])[:6]: win(c2, 0x100, 0x100, "caller's caller of " + hex(g))
def imm(w): return (w >> 5 & 0xffff) if w & 0x7fe00000 in (0x52800000,) else None
for A, B in ((1600, 900), (1280, 720), (1920, 1080)):
    ia = [i for i, w in enumerate(W) if imm(w) == A]; n = 0
    for i in ia:
        if any(imm(W[j]) == B for j in range(max(0, i - 24), min(len(W), i + 24))): win(t0 + 4 * i, 0x120, 0x160, f"{A}x{B}"); n += 1
        if n >= 25: break
fl = {struct.unpack("<I", struct.pack("<f", v))[0]: v for v in (1600.0, 900.0, 60.0, 30.0, 59.94, 1 / 30, 1 / 60)}
for i in range(len(W) - 1):   # floats made in a register
    if imm(W[i]) is not None and W[i + 1] & 0x7fe00000 == 0x72a00000 and W[i] & 31 == W[i + 1] & 31:
        v = imm(W[i]) | (W[i + 1] >> 5 & 0xffff) << 16
        if v in fl: win(t0 + 4 * i, 0x60, 0x60, f"float {fl[v]:.4f}")
for i in range(0, len(img) - 8, 4):   # size pairs in data
    if struct.unpack_from("<II", img, i) in ((1600, 900), (900, 1600)) or struct.unpack_from("<ff", img, i) == (1600.0, 900.0): print("data", hex(i), img[max(0, i - 32):i + 64].hex(), file=out)
for a, n in names.items():
    if re.search("OperationMode|PerformanceMode|GetSystemTick$|SleepThread|DisplayVsync", n):
        cs = calls.get(a, []); print(f"\n## {n} stub {a:#x} calls {[hex(c) for c in cs[:60]]}", file=out)
        if "OperationMode" in n or "PerformanceMode" in n:
            for c in cs[:8]: win(c, 0x80, 0x180, n)
        if "Sleep" in n or "Vsync" in n:
            for c in cs[:12]: win(c, 0x140, 0x80, n)
out.close()
