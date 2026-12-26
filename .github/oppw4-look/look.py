#!/usr/bin/env python3
"""Answers the questions of look.txt about the game's main with short disassembly. The output is encrypted before it leaves the runner. Usage: look.py <main NSO> <look.txt> <out.txt>
fn A = the function around A; callers A [n] = the callers of the function at A, each whole when small; at A = a window; f32 V = where a float constant is used; imm N = where a number is
made; data A LEN = words; ref A = code that forms this address."""
import re, struct, sys
import capstone, lz4.block
b = open(sys.argv[1], "rb").read(); fl = struct.unpack_from("<I", b, 12)[0]
segs = [struct.unpack_from("<III", b, 0x10 + 16 * i) for i in range(3)]; cs = struct.unpack_from("<III", b, 0x60); img = bytearray(max(m + s for _, m, s in segs))
for i, (f, m, s) in enumerate(segs): img[m:m + s] = lz4.block.decompress(b[f:f + cs[i]], uncompressed_size=s) if fl >> i & 1 else b[f:f + s]
img = bytes(img); t0, tn = segs[0][1], segs[0][2]; W = struct.unpack_from(f"<{tn // 4}I", img, t0); out = open(sys.argv[3], "w")
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM); md.skipdata = True
P = lambda *a: print(*a, file=out)
names, rel = {}, {}
mod = struct.unpack_from("<I", img, 4)[0]; dyn = mod + struct.unpack_from("<i", img, mod + 4)[0]; D = {}
while True:
    k, v = struct.unpack_from("<QQ", img, dyn); dyn += 16
    if not k: break
    D.setdefault(k, v)
def sym(n):
    st = struct.unpack_from("<I", img, D[6] + 24 * n)[0]; return img[D[5] + st:img.index(b"\0", D[5] + st)].decode()
got = {}
for a in range(D[23], D[23] + D[2], 24):
    off, info, _ = struct.unpack_from("<QQq", img, a); got[off] = sym(info >> 32)
for a in range(D[7], D[7] + D[8], 24):
    off, info, add = struct.unpack_from("<QQq", img, a); rel[off] = add if info & 0xffffffff == 1027 else sym(info >> 32)
def adrp(i):
    im = ((W[i] >> 5 & 0x7ffff) << 2 | W[i] >> 29 & 3); im -= (im >> 20) << 21; return ((t0 + 4 * i >> 12) + im) << 12
for i in range(len(W) - 3):
    if W[i] & 0x9f00001f == 0x90000010 and W[i + 1] & 0xffc003ff == 0xf9400211 and W[i + 3] == 0xd61f0220:
        g = adrp(i) + (W[i + 1] >> 10 & 0xfff) * 8
        if g in got: names[t0 + 4 * i] = got[g]
calls, refs = {}, {}
for i, w in enumerate(W):
    if w >> 26 in (0x25, 5): o = w & 0x3ffffff; o -= (o >> 25) << 26; calls.setdefault(t0 + 4 * (i + o), []).append(t0 + 4 * i)
    if w & 0x9f000000 == 0x90000000:
        r, pg = w & 31, adrp(i)
        for j in range(i + 1, min(i + 24, len(W))):
            v = W[j]
            if v >> 5 & 31 == r:
                im = v >> 10 & 0xfff
                if v & 0xffc00000 == 0x91000000: refs.setdefault(pg + im, []).append(t0 + 4 * j)
                elif v & 0x3b000000 == 0x39000000:
                    sz = 4 if (v >> 26 & 1 and v >> 30 == 0 and v >> 23 & 1) else v >> 30
                    refs.setdefault(pg + (im << sz), []).append(t0 + 4 * j)
            if v & 31 == r and v & 0x9f000000 == 0x90000000: break
starts = sorted(a for a, c in calls.items() if t0 <= a < t0 + tn and any(W[(x - t0) // 4] >> 26 == 0x25 for x in c))
starts = sorted(set(starts) | {v for v in rel.values() if isinstance(v, int) and t0 <= v < t0 + tn}); S = set(starts)
import bisect
def bounds(a):
    i = (a - t0) // 4; j = i   # back to padding / a return before a known start
    k = bisect.bisect_right(starts, a) - 1; lo = starts[k] if k >= 0 else a
    n = bisect.bisect_right(starts, a); hi = starts[n] if n < len(starts) else t0 + tn
    for q in range((lo - t0) // 4, i):
        if W[q] == 0 and W[q + 1] != 0: lo = t0 + 4 * (q + 1)
    return lo, hi
shown = {}
def show(lo, hi, mark=(), why="", most=1500):
    if (lo, hi) in shown: P(f"\n== {why} {lo:#x}: shown above"); return
    shown[lo, hi] = 1; P(f"\n== {why} {lo:#x}-{hi:#x}, {len(calls.get(lo, []))} direct callers"); pages = {}; n = 0
    for x in md.disasm(img[lo:hi], lo):
        if x.mnemonic == "udf" or x.bytes == b"\0\0\0\0": continue
        n += 1
        if n > most: P("..."); break
        note = ""; w = struct.unpack("<I", x.bytes)[0] if len(x.bytes) == 4 else 0
        if x.mnemonic in ("bl", "b") and x.op_str.startswith("#"): note = names.get(int(x.op_str[1:], 16), "")
        if w & 0x9f000000 == 0x90000000: pages[w & 31] = adrp((x.address - t0) // 4)
        elif (w >> 5 & 31) in pages and (w & 0xffc00000 == 0x91000000 or w & 0x3b000000 == 0x39000000):
            im = w >> 10 & 0xfff; sz = 0 if w & 0xffc00000 == 0x91000000 else 4 if (w >> 26 & 1 and w >> 30 == 0 and w >> 23 & 1) else w >> 30
            ad = pages[w >> 5 & 31] + (im << sz); note = f"[{ad:#x}]"
            if ad in rel: note += f" -> {rel[ad] if isinstance(rel[ad], str) else hex(rel[ad])}"
            elif w >> 26 & 1 and ad + 16 <= len(img): note += " = " + " ".join(f"{v:.5g}" for v in struct.unpack_from("<4f", img, ad)[:4 if sz == 4 else 1])
        P(f"{x.address:x}: {x.mnemonic} {x.op_str} {note}{'   <<<' if x.address in mark else ''}")
def imm(w): return (w >> 5 & 0xffff) if w & 0x7fe00000 == 0x52800000 else None
for line in open(sys.argv[2]):
    q = line.split("#")[0].split()
    if not q: continue
    P(f"\n######## {' '.join(q)}")
    try:
        op = q[0]
        if op == "fn": a = int(q[1], 16); show(*bounds(a), {a}, "function", int(q[2]) if len(q) > 2 else 1500)
        elif op == "at": a = int(q[1], 16); n = int(q[2], 16) if len(q) > 2 else 0x100; show(a - n, a + n, {a}, "window")
        elif op == "callers":
            a = bounds(int(q[1], 16))[0]; c = calls.get(a, []); P("callers of", hex(a), [hex(x) for x in c[:200]], "pointers", [hex(k) for k, v in rel.items() if v == a][:20])
            for x in c[:int(q[2]) if len(q) > 2 else 6]:
                lo, hi = bounds(x); show(*((lo, hi) if hi - lo < 0x900 else (x - 0x180, x + 0x180)), {x}, "caller")
        elif op == "ref":
            a = int(q[1], 16); c = refs.get(a, []) + [y for k, v in rel.items() if v == a for y in refs.get(k, [])]; P([hex(x) for x in c[:200]])
            for x in c[:int(q[2]) if len(q) > 2 else 6]: show(x - 0x80, x + 0x80, {x}, "use")
        elif op == "f32":
            v = struct.unpack("<I", struct.pack("<f", float(q[1])))[0]; pat = struct.pack("<I", v); i = img.find(pat, segs[1][1]); use = []
            while i >= 0:
                if i % 4 == 0 and refs.get(i): use += [(i, x) for x in refs[i]]
                elif i % 4 == 0: P("in data", hex(i), " ".join(f"{z:.5g}" for z in struct.unpack_from("<8f", img, max(0, i - 12))))
                i = img.find(pat, i + 1)
            mk = [t0 + 4 * i for i in range(len(W) - 1) if imm(W[i]) is not None and W[i + 1] & 0x7fe00000 == 0x72a00000 and imm(W[i]) | (W[i + 1] >> 5 & 0xffff) << 16 == v] + [t0 + 4 * i for i in range(len(W)) if v & 0xffff == 0 and W[i] & 0x7fe00000 == 0x52a00000 and (W[i] >> 5 & 0xffff) == v >> 16]
            P("loaded at", [hex(x) for _, x in use[:150]], "made at", [hex(x) for x in mk[:150]])
            for x in ([x for _, x in use] + mk)[:int(q[2]) if len(q) > 2 else 8]: show(x - 0x60, x + 0x60, {x}, "float")
        elif op == "imm":
            n = int(q[1], 0); c = [t0 + 4 * i for i, w in enumerate(W) if imm(w) == n]; P(len(c), [hex(x) for x in c[:200]])
            for x in c[:int(q[2]) if len(q) > 2 else 0]: show(x - 0x60, x + 0x60, {x}, "number")
        elif op == "data":
            a, n = int(q[1], 16), int(q[2], 16)
            for y in range(a, a + n, 16): P(f"{y:x}:", " ".join(f"{z:08x}" for z in struct.unpack_from("<4I", img, y)), " ".join(f"{z:.5g}" for z in struct.unpack_from("<4f", img, y)))
    except Exception as e: P("error", repr(e))
out.close()
