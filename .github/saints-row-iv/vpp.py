"""Read SRIV NVN programs from packfiles and the matching macOS probe.

No packfile is rewritten. Pass only validated stages to the pinned builder
through its per-version GLSLC capture directory. Never publish captures.
"""
from collections import Counter
import mmap
import re
import struct
import zlib

VPP = 0x51890ACE
MIB = 1 << 20
# v10 fields documented by Volition (saintsrowmods.com forum thread 3004).
# NX64 entry width, sync flush and FXO ordering cross-checked against
# jhaizhou-ops/S2Arm graphics/tools/shbake/volition_vpp.py at ef509580.
HEADER = struct.Struct('<10I')
ENTRY = struct.Struct('<I4xIII4x')


def decode(source, expected):
    """A Z_SYNC_FLUSH member can be complete without a zlib end marker."""
    if expected > 256 * MIB:
        raise ValueError('Excessive FXO output size')
    stream = zlib.decompressobj()
    out = stream.decompress(source, expected + 1)
    if len(out) != expected or stream.unconsumed_tail:
        raise ValueError('VPP size mismatch')
    return out


def u32(buf, pos):
    return struct.unpack_from('<I', buf, pos)[0]


def envelope(ctl, code):
    """Single NVN GPU section in the layout accepted by glslc_section."""
    header = bytearray(0x120)
    size = len(ctl) + len(code)
    struct.pack_into('<I', header, 0, 0x19866891)
    struct.pack_into('<I', header, 0x44, len(header) + size)
    struct.pack_into('<I', header, 0x4c, 1)
    struct.pack_into('<III', header, 0x90, size, len(header), 0)
    struct.pack_into('<4I', header, 0xc0, 0, len(ctl), len(code), len(ctl))
    return bytes(header) + ctl + code


class Programs:
    def __init__(self, api, target):
        self.api = api
        self.target = target
        self.stages = {}
        self.stats = Counter()
        self.gaps = Counter()

    def add(self, ctl, code, expected=None):
        a = self.api
        if len(ctl) < 0x760 or len(code) < 8:
            return
        stage = a.glslc_stage(ctl, code)
        if not stage or a.check('SRIV', stage, ctl, code):
            return
        key = a.skey(ctl, code)
        if expected and expected != key:
            self.stats['mismatched'] += 1
            return
        if key in self.stages:
            return
        blob = envelope(ctl, code)
        rows = a.glslc_shaders(blob, 'SRIV', need=False, offsets=(0,))
        if len(rows) != 1 or a.skey(*rows[0][2:]) != key:
            raise ValueError('Invalid NVN round trip')
        (self.target / (key + '.glslc')).write_bytes(blob)
        self.stages[key] = stage

    def scan(self, data):
        a = self.api
        if a.CTL_MAGIC not in data:
            return
        for _, _, ctl, code in a.glslc_shaders(data, 'SRIV', need=False):
            self.add(ctl, code)
        for marker in re.finditer(re.escape(a.CTL_MAGIC), data):
            c = marker.start()
            if c + 0x760 > len(data):
                continue
            cn, kn = u32(data, c + 0x20), u32(data, c + 0x704)
            if not (0x760 <= cn <= MIB and 8 <= kn <= MIB and c + cn <= len(data)):
                continue
            self.stats['controls'] += 1
            # In .fxo_nx64 the code area ends at the start of its
            # control block. Validate that exact span before other layouts.
            if c >= kn and data[c-kn:c-kn+4] in (a.GFX_MAGIC, a.CS_MAGIC):
                ctl, code = data[c:c+cn], data[c-kn:c]
                stage = a.glslc_stage(ctl, code)
                if stage and not a.check('FXO', stage, ctl, code):
                    self.add(ctl, code)
                    continue
            match = a.adjacent_shader(data, c, require_compute_exit=True)
            if match:
                self.add(*match[2:])
                continue
            # Count separated records without assuming two distant stages pair.
            pos = data.find(a.GFX_MAGIC, c + cn, c + cn + 4096)
            self.gaps[pos - c - cn if pos >= 0 else -1] += 1

    def read_capture(self, dump):
        for f in dump.glob('*.ctl'):
            other = f.with_suffix('.code')
            if re.fullmatch('[0-9a-f]{16}', f.stem) and other.is_file():
                self.add(f.read_bytes(), other.read_bytes(), f.stem)

    def pack(self, data, start, length):
        end = start + length
        if start < 0 or end > len(data) or length < HEADER.size:
            raise ValueError('VPP outside image')
        ident, version, _, size, flags, count, directory, names, raw, stored = HEADER.unpack_from(data, start)
        if ident != VPP or version != 10 or size != length or directory != count * ENTRY.size:
            raise ValueError('Unsupported VPP directory')
        self.stats['packs'] += 1
        table = start + HEADER.size
        strings = table + directory
        base = strings + names
        if base > end:
            raise ValueError('Invalid VPP name table')
        if b'.fxo_nx64' not in data[strings:base].lower():
            return
        shared = flags & 3 == 3
        records = []
        for i in range(count):
            name, offset, length, compressed = ENTRY.unpack_from(data, table + ENTRY.size * i)
            first = strings + name
            last = data.find(b'\0', first, base)
            if last < 0:
                raise ValueError('Invalid VPP member name')
            effect = data[first:last].lower().endswith(b'.fxo_nx64')
            records.append((offset, length, compressed, effect))
        if shared:
            # Condensed entries share a dictionary. The virtual alignment
            # bytes between them are absent in the compressed stream.
            if stored > end - base or stored > 256 * MIB:
                raise ValueError('Invalid condensed pack size')
            expanded = decode(data[base:base + stored], sum(r[1] for r in records))
            cursor = 0
            for offset, length, _, effect in sorted(records):
                if offset + length > raw:
                    raise ValueError('Condensed member outside virtual extent')
                if effect:
                    self.effect(expanded[cursor:cursor + length])
                cursor += length
            return
        for offset, length, compressed, effect in records:
            if not effect:
                continue
            zipped = flags & 1 and compressed != 0xffffffff
            n = compressed if zipped else length
            if n > 256 * MIB or base + offset + n > end:
                raise ValueError('Invalid FXO member size')
            block = data[base + offset:base + offset + n]
            self.effect(decode(block, length) if zipped else block)

    def effect(self, data):
        self.stats['fxo'] += 1
        self.scan(data)

    def image(self, image, fs):
        with image.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for i in range(fs.count):
                if not fs.entry(i)[4] or not fs.name(i).lower().endswith(b'.vpp_nx64'):
                    continue
                self.pack(data, *fs.entry(i)[:2])
        print('SRIV pack scan:', dict(self.stats), 'unresolved gaps', self.gaps.most_common(6))
        print('SRIV validated unique stages:', dict(Counter(self.stages.values())))
