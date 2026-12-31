"""alloc.py: whether the packer replaces Unreal's own allocator in this main, and when it does not, where the chain of the engine's ue_malloc.py ends.

Unreal's FMallocBinned3 reserves 37 GB of addresses for its pools (74 of 512 MB) while main's constructors run. An iPhone or iPad has 16 GB for them, so the game stands still there before its first
picture, while a Mac has room and boots (log of 2026-12-31: 74 pools, 37 GB asked, 15.69 GB there). The engine cuts the constructor and gives its own allocator, but only when it finds it.
The report has offsets, sizes and shapes only, no code or data of the game."""
import re, struct

POOLS = 0x940000000   # 74 x 512 MB
RET = 0xD65F03C0


class Main:
    def __init__(self, img, text, ro, data, rel): self.img, self.text, self.ro, self.data, self.rel = img, text, ro, data, rel; self._bl = self._known = None
    def word(self, a): return struct.unpack_from('<I', self.img, a)[0]
    def value(self, a): return self.rel.get(a) or (struct.unpack_from('<Q', self.img, a)[0] if a + 8 <= len(self.img) else 0)
    def code(self, v): return 0 < v < self.text and v % 4 == 0

    def branches(self):
        """{target: [(address, is a call)]}"""
        if self._bl is None:
            self._bl = {}
            for m in re.finditer(rb'[\x94-\x97\x14-\x17]', self.img[:self.text]):
                a = m.start() - 3
                if a % 4: continue
                w = self.word(a); self._bl.setdefault(a + (((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000) * 4, []).append((a, w >> 26 == 0x25))
        return self._bl

    def start(self, a):
        """The last call target or word of a table before a, with no return between: the function's start, or None"""
        if self._known is None: self._known = {t for t, l in self.branches().items() if any(c for _, c in l)} | self.pointers()
        known = self._known
        for p in range(a, max(-4, a - 0x4000), -4):
            if p in known: return p
        return None

    def pointers(self):
        if not hasattr(self, '_ptr'): self._ptr = {v for v in self.rel.values() if self.code(v)}
        return self._ptr

    def adrp(self, a):
        w = self.word(a)
        if w & 0x9F000000 != 0x90000000: return None
        imm = ((w >> 5 & 0x7FFFF) << 2 | w >> 29 & 3) << 12
        return w & 31, (a & ~0xFFF) + (imm - (1 << 33) if imm & 1 << 32 else imm)

    def addresses(self, a, end):
        """[(place, address)] of the adrp + add pairs in [a, end)"""
        regs, out = {}, []
        for p in range(a, min(end, self.text), 4):
            w, r = self.word(p), self.adrp(p)
            if r: regs[r[0]] = r[1]
            elif w & 0xFFC00000 == 0x91000000 and (w >> 5 & 31) in regs: out.append((p, regs[w >> 5 & 31] + (w >> 10 & 0xFFF)))
        return out

    def shape(self, f):
        w = self.word(f)
        if w == RET: return 'returns'
        if w & 0xFFE0001F == 0x52800000 and self.word(f + 4) == RET: return f'returns {w >> 5 & 0xFFFF}'
        if w >> 26 == 5: return 'jumps on'
        n = next((i for i in range(400) if f + 4 * i < self.text and self.word(f + 4 * i) == RET), None)
        return 'code' if n is None else f'code, first return after {n} instructions'


def names(g):
    out = []
    for enc, wide in (('utf-8', 1), ('utf-16-le', 2)):
        for m in re.finditer(re.escape('Binned'.encode(enc)), g.img[g.ro:g.data]):
            a = g.ro + m.start()
            while a > g.ro and g.img[a - wide:a] != b'\0' * wide and m.start() + g.ro - a < 64: a -= wide
            raw = g.img[a:a + 80 * wide].decode(enc, 'replace').split('\0')[0]
            if re.fullmatch(r'[\w ]{1,40}', raw): out.append((a, enc, raw))
    return out


def getters(g, name):
    tail, out, a = struct.pack('<I', 0x91000000 | (name & 0xFFF) << 10), [], -1
    while (a := g.img.find(tail, a + 1, g.text)) >= 0:
        if a % 4 == 0 and a >= 4 and (r := g.adrp(a - 4)) and r == (0, name & ~0xFFF): out.append((a - 4, g.word(a + 4) == RET))
    return out


def reservations(g):
    """Where the 37 GB are made as a constant: both halves in one register, a few instructions apart"""
    out = []
    for m in re.finditer(rb'(?s)[\x20-\x3f]\x01\xc0[\xd2\xf2]', g.img[:g.text]):   # movz / movk xD, #9, lsl #32
        a = m.start(); d = g.word(a) & 31
        if a % 4: continue
        for p in range(max(0, a - 16), min(g.text, a + 20), 4):
            if g.word(p) & ~(1 << 29) == 0xD2A80000 | d and p != a: out.append(a); break
    return out


def table(g, at):
    """The table of functions around a data word: (its first word, [functions])"""
    vt = at
    while vt - 8 >= g.data and g.code(g.value(vt - 8)): vt -= 8
    slots = []
    while g.code(g.value(vt + 8 * len(slots))) and len(slots) < 40: slots.append(g.value(vt + 8 * len(slots)))
    return vt, slots


def describe(g):
    lines, tables, seen = [], [], set()
    for a, enc, raw in names(g):
        got = getters(g, a); lines.append(f'name {raw!r} ({enc}) at {a:#x}; code that gives it: ' + (', '.join(f'{x:#x}{"" if ok else " (does more)"}' for x, ok in got) or 'none'))
        for x, _ in got:
            places = [o for o, v in g.rel.items() if v == x and o >= g.data]; lines.append(f'  {x:#x} in tables at: ' + (', '.join(f'{o:#x}' for o in places) or 'none')); tables += [(o, x) for o in places]
    for a in reservations(g):
        f = g.start(a); calls = g.branches().get(f, []) if f is not None else []
        lines.append(f'37 GB made at {a:#x}, in the function at {f if f is None else hex(f)}, called at: ' + (', '.join(f'{p:#x}{"" if c else " (jump)"}' for p, c in calls) or 'none'))
        if f is not None: tables += [(t, None) for _, t in g.addresses(f, a + 0x800) if g.data <= t < len(g.img) and t % 8 == 0 and g.code(g.value(t))]
    for at, getter in tables:
        vt, slots = table(g, at)
        if vt in seen or len(slots) < 8: continue
        seen.add(vt); lines.append(f'table at {vt:#x}, {len(slots)} functions, words before it {g.value(vt - 16):#x} {g.value(vt - 8):#x}')
        lines += [f'  {i:2} {f:#x} {g.shape(f)}{"  <- name" if f == getter else ""}' for i, f in enumerate(slots)]
        lo = vt & 0xFFF; uses = [a for a in range(0, g.text, 4) if (w := g.word(a)) & 0xFFFFFC00 & ~0x3E0 == 0x91000000 | lo << 10 and any((r := g.adrp(p)) and r == (w >> 5 & 31, vt & ~0xFFF) for p in range(max(0, a - 32), a, 4))]
        for a in uses:
            f = g.start(a); lines.append(f'  its address is made at {a:#x}, in {f if f is None else hex(f)}, called at: ' + (', '.join(f'{p:#x}{"" if c else " (jump)"}' for p, c in (g.branches().get(f, []) if f is not None else [])) or 'none'))
    return lines


def report(path):
    """(whether the engine replaces the allocator, or None when main has none of this kind; the text)"""
    import nso, ue_malloc
    m = nso.read(str(path)); img = bytes(m.image); at = (m.text_end, m.segments[1][0], m.segments[2][0])
    calls, _, _, _, why = ue_malloc.find(img, *at, len(img) + m.bss)
    if calls: return True, why
    g = Main(img, *at, ue_malloc.relocated(img)); more = describe(g)
    return (False if more else None), '\n'.join([why, *more])
