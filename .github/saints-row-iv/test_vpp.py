"""Run with the pinned engine as cwd. All data is synthetic."""
import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib
os.environ['DM_GAME'] = '0100000000010000'
import build
import shader_split as api
from vpp import Programs, VPP


class VppTest(unittest.TestCase):
    def test_shader(self):
        with tempfile.TemporaryDirectory() as root:
            ctx = Programs(api, Path(root))
            ctl, code = bytearray(0x850), bytearray(0x100)
            ctl[:4], code[:4] = api.CTL_MAGIC, api.GFX_MAGIC
            struct.pack_into('<I', ctl, 0x20, len(ctl))
            struct.pack_into('<I', ctl, 0x704, len(code))
            struct.pack_into('<I', code, 0x30, 1 << 10)
            data = bytes(code + ctl)
            name = b'test.fxo_nx64\0'
            compressor = zlib.compressobj()
            member = compressor.compress(data) + compressor.flush(zlib.Z_SYNC_FLUSH)
            def pack(block, flags=0x4801, raw=len(data)):
                size = 64 + len(name) + len(block)
                return (struct.pack('<10I', VPP, 10, 0, size, flags, 1, 24, len(name), raw, len(block))
                        + struct.pack('<6I', 0, 0, 0, raw, len(block), 1) + name + block)
            for bad in (pack(member[:3]), pack(member, raw=len(data)-1), pack(member)[:-1]):
                with self.assertRaises(ValueError):
                    ctx.pack(bad, 0, len(bad))
            self.assertFalse(ctx.stages)
            for blob in (pack(member), pack(member, 0x4803), pack(zlib.compress(data)), pack(data, 0)):
                ctx.pack(blob, 0, len(blob))
            self.assertEqual(ctx.stats['fxo'], 4)
            self.assertEqual(list(ctx.stages.values()), ['vs'])
            ctx.scan(data)
            ctx.scan(data[:-5])
            self.assertEqual(len(ctx.stages), 1)
            items = list(Path(root).glob('*.glslc'))
            self.assertEqual(len(items), 1)
            self.assertEqual(api.glslc_shaders(items[0].read_bytes(), 'test')[0][2:], (bytes(ctl), bytes(code)))


if __name__ == '__main__':
    unittest.main()
