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
BLOCK = 16 * MIB
OVERLAP = MIB
ZHEAD = re.compile(b'\x78[\x01\x5e\x9c\xda]')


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

    def inflate(self, data, start, end):
        """Accept only full streams with a valid checksum. Cap expansion."""
        obj = zlib.decompressobj()
        at, total, blocks = start, 0, []
        try:
            while at < end and total < 512 * MIB:
                chunk = data[at:min(end, at + (256 if at == start else 65536))]
                out = obj.decompress(chunk, BLOCK)
                total += len(out)
                blocks.append(out)
                if obj.eof:
                    self.stats['zlib'] += 1
                    if total >= 0x760:
                        self.scan(b''.join(blocks))
                    return at + len(chunk) - len(obj.unused_data)
                consumed = len(chunk) - len(obj.unconsumed_tail)
                if not consumed:
                    break
                at += consumed
        except zlib.error:
            pass
        return start + 2

    def pack(self, data, start, length):
        end = start + length
        if length < 40:
            return
        descriptor, version, _, _, flags, count, directory, names, _, _ = struct.unpack_from('<10I', data, start)
        kind = (version, flags) if descriptor == VPP else ('unknown', 0)
        self.stats[kind] += 1
        # The NX archives can contain nested packfiles. Search independently
        # of a fixed entry width, without interpreting names as host paths.
        if descriptor == VPP and 40 + directory + names <= length:
            header = data[start:start + min(40 + directory + names, 16 * MIB)]
            if b'shader' in header.lower():
                print('SRIV shader directory:', kind, 'entries', count, 'bytes', length)
        for base in range(start, end, BLOCK):
            self.scan(data[max(start, base - OVERLAP):min(end, base + BLOCK + OVERLAP)])
        pos = start
        while match := ZHEAD.search(data, pos, end):
            pos = self.inflate(data, match.start(), end)

    def image(self, image, fs):
        with image.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for i in range(fs.count):
                if not fs.entry(i)[4] or not fs.name(i).lower().endswith(b'.vpp_nx64'):
                    continue
                self.pack(data, *fs.entry(i)[:2])
        print('SRIV pack scan:', dict(self.stats), 'unresolved gaps', self.gaps.most_common(6))
        print('SRIV validated unique stages:', dict(Counter(self.stages.values())))
