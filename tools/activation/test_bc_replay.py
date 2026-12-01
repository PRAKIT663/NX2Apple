"""Synthetic regressions for the fallback renderer. No game data or GPU needed.

On Darwin, also type-check the new replay routines against the actual iOS
Metal SDK. A successful run does not replace on-device rendering tests.
"""
from pathlib import Path
import ast
import os
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(sys.argv.pop(1)).resolve()
MTL = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()


def function(name):
    start = MTL.index("static int " + name + "(")
    return MTL[start:MTL.index("\n}\n", start) + 3]


def compile_run(source, extra=()):
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "check.c"
        exe = Path(d) / "check"
        c.write_text(source)
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O2", "-Wall",
                        str(c), *map(str, extra), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


class BCReplay(unittest.TestCase):
    def test_mip_region_bounds(self):
        compile_run("#include <assert.h>\n#include <stdint.h>\n#include <stddef.h>\n" +
                    function("bc_replay_extent") + r'''
int main(void) {
    assert(bc_replay_extent(128, 128, 4, 8, 12, 16, 16, 48));
    assert(bc_replay_extent(7, 5, 4, 4, 3, 1, 8, 8));
    assert(bc_replay_extent(1, 1, 0, 0, 1, 1, 16, 16));
    assert(!bc_replay_extent(8, 8, 0, 0, 3, 4, 8, 8));
    assert(!bc_replay_extent(8, 8, 1, 0, 4, 4, 8, 8));
    assert(!bc_replay_extent(8, 8, 4, 4, 8, 4, 8, 16));
    assert(!bc_replay_extent(8, 8, 0, 0, 8, 4, 16, 31));
    assert(!bc_replay_extent(8, 8, -4, 0, 4, 4, 8, 8));
    assert(!bc_replay_extent(8, 8, 0, 0, 0, 4, 8, 8));
    assert(!bc_replay_extent(8, 8, 0, 0, 4, 4, 4, 8));
    return 0;
}
''')

    def test_gpu_replay_order_and_one_way_alias(self):
        upload = function("bc_replay_upload")
        alias = function("bcp_fallback_copy")
        self.assertIn("!no_bc()", upload)
        self.assertIn("!no_bc()", alias)
        self.assertIn("!bcd_fmt(gt->d.format)", upload)
        self.assertIn("p[5] = (uint32_t)x; p[6] = (uint32_t)y", upload)
        self.assertIn("pp[5] = pp[6] = 0", MTL)
        self.assertIn("dst.write(o[i], q + uint2(p.x, p.y))", MTL)
        self.assertEqual(upload.count("(void)blit_raw();"), 2)
        self.assertLess(upload.index("enc_c_dispatch"), upload.index("enc_b_copy_buffer_texture"))
        self.assertLess(alias.index("enc_b_copy_texture_buffer"), alias.index("bc_replay_upload"))
        self.assertLess(alias.index("bc_replay_upload"), alias.index("gsb_store_buf"))
        self.assertIn("raw.gpuAddress + off, row, img", alias)
        self.assertIn("bcp_kind(t) <= 0", function("bcp_fallback_find"))
        self.assertIn("!no_bc();", function("bcp_on"))
        self.assertIn("if (bcp_find(t, &o)) bcp_after_to(t, &o, level, r);", MTL)

    @unittest.skipUnless(sys.platform == "darwin", "iOS SDK only on Xcode runner")
    def test_ios_metal_typecheck(self):
        declarations = r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <os/lock.h>
typedef struct { int xoffset,yoffset,zoffset,width,height,depth; } NVNcopyRegion;
typedef struct { struct { unsigned format,width,height; } d; const void *mem; } tex_t;
typedef struct { int id; tex_t t; } bcp_ent;
typedef struct { uint32_t n,cap; bcp_ent e[]; } bcp_cell;
typedef struct { int n; } nvn_hmap;
extern nvn_hmap g_bcp_idx;
extern os_unfair_lock g_bcp_lk;
extern id<MTL4ArgumentTable> g_ct;
extern int no_bc(void), bcd_fmt(uint32_t), bcp_kind(const tex_t *);
extern int bcp_match(const tex_t *, int, const tex_t *, int);
extern const bcp_cell *nvn_hm_get(nvn_hmap *, const void *);
extern int nvn_fmt_bpb(uint32_t,int *,int *), nvn_bc_astc_fmt(uint32_t,uint32_t *,int *);
extern int is_astc4(MTLPixelFormat), bc_unpack(uint32_t,uint32_t *,int *);
extern id<MTLComputePipelineState> bca_pso(void), bcd_pso(void);
extern size_t arena_alloc(size_t, __strong id<MTLBuffer> *);
extern void fam_prepare_write(id<MTLTexture>,int), fam_mark_valid(id<MTLTexture>), tu_wrote(id);
extern int fam_is_valid(id<MTLTexture>);
extern id<MTLTexture> tex_mtl_replay(const tex_t *);
extern size_t mtl_pf_bytes(MTLPixelFormat);
extern id<MTL4ComputeCommandEncoder> blit_raw(void), dispatch_enc(void), blit(void);
extern void enc_c_pso(id,id<MTLComputePipelineState>), enc_c_args(id,uint64_t,NSUInteger), enc_c_dispatch(id,MTLSize,MTLSize);
extern void enc_b_copy_buffer_texture(id,id<MTLBuffer>,NSUInteger,NSUInteger,NSUInteger,MTLSize,id<MTLTexture>,NSUInteger,NSUInteger,MTLOrigin);
extern void enc_b_copy_texture_buffer(id,id<MTLTexture>,NSUInteger,NSUInteger,MTLOrigin,MTLSize,id<MTLBuffer>,NSUInteger,NSUInteger,NSUInteger);
extern void defer_obj_unref(id), gsb_store_buf(const tex_t *,unsigned,unsigned,unsigned,const NVNcopyRegion *,uint64_t,size_t,size_t);
#define MLOG(...) ((void)0)
"""
        names = ("bc_replay_extent", "bc_replay_upload", "bcp_fallback_find", "bcp_fallback_copy")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "replay.m"
            f.write_text(declarations + "\n".join(function(n) for n in names))
            sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
            subprocess.run(["xcrun", "--sdk", "iphoneos", "clang", "-target", "arm64-apple-ios18.0",
                            "-isysroot", sdk, "-fobjc-arc", "-fsyntax-only", "-Werror=implicit-function-declaration",
                            str(f)], check=True)

    @unittest.skipUnless(sys.platform == "darwin", "Metal compiler only on Xcode runner")
    def test_msl_decoder_compile(self):
        # The shader is compiled from its real source, not a hand-copied equivalent.
        probe = subprocess.run(["xcrun", "--sdk", "iphoneos", "--find", "metal"],
                               capture_output=True, text=True)
        if probe.returncode:
            self.skipTest("Offline Metal compiler is not installed")
        start = MTL.index("static const char k_bcd_msl[] =")
        end = MTL.index("static int bcd_fmt", start)
        import re
        lines = []
        for line in MTL[start:end].splitlines():
            match = re.match(r'\s*("(?:[^"\\]|\\.)*")', line)
            if match:
                lines.append(ast.literal_eval(match[1]))
        self.assertIn("kernel void bcd", "".join(lines))
        with tempfile.TemporaryDirectory() as d:
            shader = Path(d) / "decode.metal"
            shader.write_text("".join(lines))
            subprocess.run(["xcrun", "--sdk", "iphoneos", "metal", "-c", str(shader),
                            "-o", str(Path(d) / "decode.air")], check=True)

    def test_bc1_alpha_bc4_bc5_bc6_bc7_edges(self):
        dec = ENGINE / "dm/gfx/tex/nvn_bcdec.c"
        trans = ENGINE / "dm/gfx/tex/nvn_bc2astc.c"
        header = ENGINE / "dm/gfx/tex"
        compile_run(r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "nvn_bcdec.h"
#include "nvn_bc2astc.h"
int main(void) {
    // All indices 3 in BC1 three-colour mode: RGB is opaque black,
    // RGBA is transparent black. Repeat in sRGB.
    _Alignas(8) uint8_t src[64] = {0,0,1,0,255,255,255,255};
    _Alignas(8) uint8_t out[512], ref[512];
    for (unsigned f=0x41; f<=0x46; f++) {
        if (f==0x43 || f==0x44) continue;
        memset(out, 0xab, sizeof out);
        assert(!nvn_bc_decode(f,src,8,4,4,out,16));
        for (int i=0;i<16;i++) {
            assert(out[4*i]==0 && out[4*i+1]==0 && out[4*i+2]==0);
            assert(out[4*i+3] == ((f==0x41 || f==0x45) ? 255 : 0));
        }
    }
    // Signed BC4/5 endpoint values and odd row pitches.
    memset(src,0,sizeof src); src[0]=129;src[1]=127; src[8]=127;src[9]=129;
    assert(!nvn_bc_decode(0x4a,src,8,4,4,out,4));
    assert((int8_t)out[0]==-127);
    assert(!nvn_bc_decode(0x4c,src,16,4,4,out,8));
    assert((int8_t)out[0]==-127 && (int8_t)out[1]==127);
    // BC6H zero block produces RGB zero with half-float alpha one;
    // BC7 mode 6 zero endpoints produce zero RGBA. Both odd mips
    // and unaligned staging addresses must match aligned references.
    for (unsigned f=0x4d;f<=0x50;f++) {
        unsigned pf; int bpp;
        assert(nvn_bc_unpacked(f,&pf,&bpp));
        assert(bpp==(f>=0x4f?8:4));
        assert(pf==(f==0x4d?70:f==0x4e?71:115));
        memset(src,0,sizeof src); if(f<=0x4e) src[0]=0x40;
        assert(!nvn_bc_decode(f,src,16,4,4,ref,4*bpp));
        if (f>=0x4f) {
            for (int i=0;i<16;i++) assert(ref[8*i+6]==0 && ref[8*i+7]==0x3c);
        } else {
            for(int i=0;i<64;i++) assert(ref[i]==0);
        }
        memmove(src+1,src,16);
        memset(out,0xab,sizeof out);
        assert(!nvn_bc_decode(f,src+1,16,3,2,out+1,3*bpp+1));
        for(int y=0;y<2;y++) {
            assert(!memcmp(out+1+y*(3*bpp+1),ref+y*4*bpp,3*bpp));
            assert(out[1+y*(3*bpp+1)+3*bpp]==0xab);
        }
        assert(out[0]==0xab && out[1+2*(3*bpp+1)]==0xab);
        assert(nvn_bc_decode(f,src,15,4,4,out,4*bpp)==-1);
        assert(nvn_bc_decode(f,src,16,4,4,out,4*bpp-1)==-1);
    }
    // ASTC transcoder: odd dimensions and sRGB preserve the mapping;
    // output padding must not be overwritten.
    unsigned pf; int kind;
    assert(nvn_bc_astc_fmt(0x46,&pf,&kind) && pf==186);
    memset(src,0,sizeof src); memset(out,0xab,sizeof out);
    assert(!nvn_bc2astc(0x46,src,16,5,3,out,48));
    for(int i=32;i<48;i++) assert(out[i]==0xab);
    return 0;
}
''', ["-I", header, dec, trans])


if __name__ == "__main__":
    unittest.main()
