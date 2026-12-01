"""Verify the pinned fallback upload paths keep the original BC source.

This tests the actual patched C helper using a stub storage writer, not Metal
execution or the game's terrain. Hardware rendering still needs device tests.
"""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(sys.argv.pop(1)).resolve()


class BCUploadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()
        start = cls.source.index("static void copy_b2t(")
        end = cls.source.index("// No BC + Legacy Device Pack:", start)
        cls.copy = cls.source[start:end]

    def test_both_fallbacks_preserve_original_source(self):
        astc = self.copy.index("if (is_astc4(t.pixelFormat)")
        decoded = self.copy.index("if (bc_unpack(c->tex->d.format")
        native = self.copy.index("// Into Metal's order")
        call = "bc_fallback_store_upload(c, level, layer0, is3d, (unsigned)nz, sb.gpuAddress + mo, row, img);"
        for branch in (self.copy[astc:decoded], self.copy[decoded:native]):
            self.assertEqual(branch.count(call), 1)
            self.assertLess(branch.index("enc_b_copy_buffer_texture"), branch.index(call))
            self.assertIn(call + "\n        return;", branch)
        self.assertNotIn("bc_fallback_store_upload", self.copy[native:])
        self.assertIn("gsb_store_buf(c->tex, level,", self.copy[native:])

    def test_helper_preserves_region_and_stride(self):
        start = self.source.index("static void bc_fallback_store_upload(")
        end = self.source.index("static void copy_b2t(", start)
        helper = self.source[start:end]
        harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
typedef struct { int xoffset, yoffset, zoffset, width, height; } NVNcopyRegion;
typedef struct { struct { unsigned format; } d; } tex_t;
typedef struct { const tex_t *tex; NVNcopyRegion r; } p_copy_b2t;
static uint64_t g_gsb_stores;
static unsigned calls, logs, expected_slice;
static int eligible;
static const p_copy_b2t *expected;
#define MLOG(...) (++logs)
static void gsb_store_buf(const tex_t *t, unsigned level, unsigned slice,
                          unsigned n, const NVNcopyRegion *r, uint64_t src,
                          size_t row, size_t img) {
    assert(t == expected->tex && r == &expected->r);
    assert(level == 4 && slice == expected_slice && n == 3);
    assert(src == 0x123456789ULL && row == 96 && img == 768);
    calls++;
    if (eligible) g_gsb_stores++;
}
''' + helper + r'''
int main(void) {
    const tex_t t = {{0x4e}};
    const p_copy_b2t c = {&t, {4, 8, 2, 16, 32}};
    expected = &c;
    expected_slice = 7; eligible = 1;
    bc_fallback_store_upload(&c, 4, 5, 0, 3, 0x123456789ULL, 96, 768);
    assert(calls == 1 && logs == 1);
    expected_slice = 2;
    bc_fallback_store_upload(&c, 4, 5, 1, 3, 0x123456789ULL, 96, 768);
    assert(calls == 2 && logs == 2);
    eligible = 0;
    bc_fallback_store_upload(&c, 4, 5, 1, 3, 0x123456789ULL, 96, 768);
    assert(calls == 3 && logs == 2);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "test.c"
            exe = Path(d) / "test"
            src.write_text(harness)
            cc = os.environ.get("CC") or shutil.which("cc")
            self.assertIsNotNone(cc, "C compiler required")
            subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                            str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
