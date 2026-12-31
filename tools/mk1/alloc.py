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


# ---- what each function of the table does with its arguments: enough to tell Malloc from Realloc from GetAllocationSize ----
def disassemble(img, a, end):
    """[(address, mnemonic, operands)]"""
    import capstone
    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN); cs.skipdata = True
    return [(i.address, i.mnemonic, i.op_str) for i in cs.disasm(img[a:end], a)]


READS_FIRST = re.compile(r'(st\w*|cmp|cmn|tst|ccmp|ccmn|cbn?z|tbn?z|br|blr|prfm|fcmp)$')   # their first operand is read, not written


def facts(g, f, slots, imports, depth=1, limit=700):
    """A line on the function at f: the arguments it reads and their widths, what it stores through them, the table's functions it calls, and the values it returns"""
    tag = {f'{i}': f'x{i}' for i in range(5)}; fresh = set(tag); args, stores, calls, rets, last = {}, [], [], [], '?'
    end = next((a for a in range(f + 4, min(f + 4 * limit, g.text), 4) if a in g.pointers() or any(c for _, c in g.branches().get(a, []))), min(f + 4 * limit, g.text))
    def call(t, how):
        name = imports(t)
        if t in slots: calls.append(f'{how} slot {slots.index(t)}')
        elif name: calls.append(name)
        else:
            inner = sorted({n for _, m, o in disassemble(g.img, t, min(t + 1200, g.text)) if m == 'bl' and (n := imports(int(o.lstrip('#'), 16)))}) if depth else []
            calls.append(f'{t:#x}' + (f' (with {", ".join(inner[:4])})' if inner else ''))
    for a, m, ops in disassemble(g.img, f, end):
        regs = re.findall(r'\b([xw])(\d+|zr)\b', ops); first = regs[0] if regs else None
        mem = re.search(r'\[x(\d+)(?:, #(-?\w+))?\]', ops); reads = regs if READS_FIRST.match(m) else regs[1:]
        if m == 'movk': reads = regs
        for w, r in reads:
            if r in fresh and r in tag and tag[r] == f'x{r}': args.setdefault(int(r), set()).add(w)
        if m in ('blr', 'br') and first:
            t = tag.get(first[1], ''); calls.append(f'{"jumps to" if m == "br" else "calls"} {t}' if t.startswith('slot') else 'a pointer')
        if m in ('bl', 'b') and (h := re.match(r'#?(0x[0-9a-f]+)', ops)):
            t = int(h[1], 16)
            if m == 'bl' or not f <= t < end: call(t, 'calls' if m == 'bl' else 'jumps to')
        if m == 'bl' or m == 'blr':
            for r in [r for r in tag if int(r) < 19]: del tag[r]
            fresh.clear(); last = 'a call\'s'
            continue
        if m.startswith('st') and mem and (t := tag.get(mem[1], '')) in ('x1', 'x2', 'x3', 'x4') and first: stores.append(f'{ {"x": 64, "w": 32}[first[0]] if m in ("str", "stur", "stp") else m} at [{t}{" + " + mem[2] if mem[2] else ""}]')
        if m == 'ret': rets.append(last)
        if first and first in regs and not READS_FIRST.match(m) and m != 'ret':
            d = first[1]; new = None
            if m == 'mov' and len(regs) == 2 and regs[1][1] in tag: new = tag[regs[1][1]]
            elif m == 'ldr' and mem:
                t = tag.get(mem[1])
                if t == 'x0' and not mem[2]: new = 'table'
                elif t == 'table': new = f'slot {int(mem[2] or "0", 0) // 8}'
            fresh.discard(d); tag.pop(d, None)
            if new: tag[d] = new
            if d == '0': k = re.fullmatch(r'[xw]0, (#\w+|[xw]zr)', ops) if m in ('mov', 'movz') else None; last = first[0] + '0' + (f' = {k[1]}' if k else '')
    uniq = lambda l: list(dict.fromkeys(l))
    return (f'{(end - f) // 4} instructions; reads ' + (', '.join('/'.join(sorted(f'{w}{r}' for w in ws)) for r, ws in sorted(args.items())) or 'no argument') + ('; stores ' + ', '.join(uniq(stores)[:4]) if stores else '')
            + ('; ' + ', '.join(uniq(calls)[:10]) if calls else '') + ('; returns ' + ', '.join(uniq(rets)[:4]) if rets else ''))


def import_names(g):
    """A function: the name of the imported function a stub in main jumps to, or None"""
    img = g.img; slots = {}
    try:
        mod = struct.unpack_from('<I', img, 4)[0]; dyn = mod + struct.unpack_from('<i', img, mod + 4)[0]; tags = {}
        for i in range(4096):
            t, v = struct.unpack_from('<qQ', img, dyn + 16 * i)
            if not t: break
            tags.setdefault(t, v)
        for r in range(tags[23], tags[23] + tags[2], 24):
            at, info = struct.unpack_from('<QQ', img, r); n = tags[5] + struct.unpack_from('<I', img, tags[6] + 24 * (info >> 32))[0]; slots[at] = img[n:img.index(b'\0', n)].decode('latin1')
    except (KeyError, struct.error, ValueError): pass
    def name(t):
        if not 0 <= t < g.text - 8 or not (r := g.adrp(t)): return None
        w = g.word(t + 4); return slots.get(r[1] + (w >> 10 & 0xFFF) * 8) if w & 0xFFC003E0 == 0xF9400000 | r[0] << 5 else None
    return name


def callers(g, site):
    """How the rest of main calls the allocator: {table offset: [calls, widths of x1 and x2 set just before, constants in w2]}, by the global the object goes to after the constructor call at site"""
    regs, kept = {}, set()
    for p in range(site - 0x80, site + 0x100, 4):
        w, r = g.word(p), g.adrp(p)
        if r: regs[r[0]] = r[1]
        elif w & 0xFFC00000 == 0xF9000000 and (w >> 5 & 31) in regs and p > site: kept.add(regs[w >> 5 & 31] + (w >> 10 & 0xFFF) * 8)
        elif w & 0xFFC00000 == 0xF9400000 and (w >> 5 & 31) in regs and (q := g.rel.get(regs[w >> 5 & 31] + (w >> 10 & 0xFFF) * 8)): regs[w & 31] = q
    out = {}
    for m in re.finditer(rb'(?s)\x00\x00\x40\xf9|[\x01-\x1f]\x00\x40\xf9', g.img[:g.text]):   # ldr xV, [x0]
        a = m.start()
        if a % 4 or a < 64: continue
        v = g.word(a) & 31; x0 = {}; obj = None
        for p in range(a - 64, a, 4):
            w, r = g.word(p), g.adrp(p)
            if r: x0[r[0]] = r[1]
            elif w & 0xFFC00000 == 0xF9400000:
                n, d = w >> 5 & 31, w & 31; t = x0.get(n); t = None if t is None else t + (w >> 10 & 0xFFF) * 8
                if d == 0: obj = t
                x0[d] = g.rel.get(t) if t is not None else None
        if obj not in kept: continue
        off, fn = None, None
        for p in range(a + 4, a + 40, 4):
            w = g.word(p)
            if w & 0xFFC003E0 == 0xF9400000 | v << 5: off, fn = (w >> 10 & 0xFFF) * 8, w & 31
            elif fn is not None and w & 0xFFDFFFFF == 0xD61F0000 | fn << 5:
                row = out.setdefault(off, [0, {1: set(), 2: set()}, set()]); row[0] += 1
                for _, mn, ops in disassemble(g.img, a - 48, p):
                    if (h := re.match(r'([xw])([12]), ?(.*)', ops)) and not READS_FIRST.match(mn): row[1][int(h[2])].add(h[1]); h[2] == '2' and h[3].startswith('#') and row[2].add(h[3])
                break
    return kept, out


def behaviour(g):
    for a, _, _ in names(g):
        for x, _ in getters(g, a):
            for o in [o for o, v in g.rel.items() if v == x and o >= g.data]:
                vt, slots = table(g, o); imports = import_names(g); lines = [f'what the functions of the table at {vt:#x} do:']
                for i, f in enumerate(slots):
                    try: lines.append(f'  {i:2} {facts(g, f, slots, imports)}')
                    except Exception as e: lines.append(f'  {i:2} not read ({type(e).__name__}: {e})')
                made = [f for _, f in ((a, g.start(a)) for a in reservations(g)) if f is not None and f not in slots]
                for site in sorted({p for f in made for p, c in g.branches().get(f, []) if c}):
                    kept, rows = callers(g, site); lines.append(f'the object made at {site:#x} is kept at {", ".join(hex(k) for k in sorted(kept)) or "?"}; calls through it:')
                    lines += [f'  slot {off // 8}: {n} calls, x1 as {"/".join(sorted(w[1])) or "-"}, x2 as {"/".join(sorted(w[2])) or "-"}' + (f', constants {", ".join(sorted(k)[:6])}' if k else '') for off, (n, w, k) in sorted(rows.items())]
                return lines
    return []


MANY = 20   # a few direct calls are the allocator's own; a game built with a fixed allocator class has thousands


def direct(g, vt):
    """{slot: calls of that function, from functions outside the table, that do not go through it}: with many, the host's functions in the table would be passed by"""
    _, slots = table(g, vt); own = set(slots)
    def inside(a): return (f := g.start(a)) in own and a - f < 0xC00   # further on it is a function whose start is not known
    return {i: sum(1 for a, _ in g.branches().get(f, []) if not inside(a)) for i, f in enumerate(slots[3:12], 3)}


def report(path):
    """(whether the engine replaces the allocator, or None when main has none of this kind; the text)"""
    import nso, ue_malloc
    m = nso.read(str(path)); img = bytes(m.image); at = (m.text_end, m.segments[1][0], m.segments[2][0])
    calls, vt, _, _, why = ue_malloc.find(img, *at, len(img) + m.bss)
    g = Main(img, *at, ue_malloc.relocated(img))
    if calls:
        n = direct(g, vt); why += '\ncalls that pass the table by: ' + ', '.join(f'slot {i}: {k}' for i, k in n.items())
        return (True, why) if max(n.values()) < MANY else (False, why + '\nThe game calls its allocator directly, so replacing the table is not enough')
    more = describe(g)
    try: more += behaviour(g)
    except Exception as e: more.append(f'the functions could not be read ({type(e).__name__}: {e})')
    return (False if more else None), '\n'.join([why, *more])
