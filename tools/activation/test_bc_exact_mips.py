"""Exact BC mip provenance: synthetic checks, including host object lifetime."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(sys.argv.pop(1)).resolve()
SOURCE = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()


def function(name):
    start = SOURCE.index("static int " + name + "(")
    return SOURCE[start:SOURCE.index("\n}\n", start) + 3]


def run(src, flags=(), suffix="c"):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / ("check." + suffix)
        exe = Path(d) / "check"
        path.write_text(src)
        subprocess.run([os.environ.get("CC", "cc"), str(path), *flags, "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


class ExactMips(unittest.TestCase):
    def test_geometry_and_budget(self):
        run(r'''
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include <assert.h>
typedef struct { int xoffset,yoffset,zoffset,width,height,depth; } NVNcopyRegion;
enum { BC_RAW_BUDGET = 16 << 20, BC_RAW_MIP_MAX = 64 << 10, BC_RAW_OVERHEAD = 256 };
static _Atomic size_t g_bc_raw_bytes;
''' + function("bc_raw_reserve") + function("bc_raw_full_copy") + r'''
int main(void) {
    assert(!bc_raw_reserve(0)); assert(!bc_raw_reserve(BC_RAW_MIP_MAX+1));
    for (int i=0;i<BC_RAW_BUDGET/(BC_RAW_MIP_MAX + BC_RAW_OVERHEAD);i++) assert(bc_raw_reserve(BC_RAW_MIP_MAX));
    assert(!bc_raw_reserve(BC_RAW_MIP_MAX)); atomic_fetch_sub(&g_bc_raw_bytes, BC_RAW_MIP_MAX + BC_RAW_OVERHEAD);
    assert(bc_raw_reserve(BC_RAW_MIP_MAX));
    NVNcopyRegion r={0,0,0,128,128,1}, d=r;
    assert(bc_raw_full_copy(128,128,128,128,&r,&d));
    assert(!bc_raw_full_copy(256,128,128,128,&r,&d));
    d.xoffset=4; assert(!bc_raw_full_copy(128,128,128,128,&r,&d));
    d=r; d.depth=2; assert(!bc_raw_full_copy(128,128,128,128,&r,&d));
    r.width=d.width=1; r.height=d.height=1; r.depth=d.depth=0;
    assert(bc_raw_full_copy(1,1,1,1,&r,&d));
}
''', ("-std=c11", "-Wall", "-Werror"))

    def test_provenance_is_only_used_for_exact_copy(self):
        copy = function("bc_raw_copy_store")
        self.assertIn("!no_bc()", copy)
        self.assertIn("(c->flags & ~NVN_COPY_FLAGS_ENGINE_2D_BIT)", copy)
        self.assertIn("s.parentTexture || d.parentTexture", copy)
        self.assertIn("bc_raw_full_copy", copy)
        self.assertIn("bc_raw_get(s, sl)", copy)
        self.assertIn("r->bytes.length != img", copy)
        self.assertIn("gsb_store_buf(c->dst, dl, 0, 1", copy)
        self.assertIn("bc_raw_drop(o); tu_stamp(o, 1)", SOURCE)
        self.assertIn("if (decoded && z == 1 && layers == 1", SOURCE)
        self.assertIn("if (d && !raw_stored) gsb_store", SOURCE)
        self.assertIn("bc_raw_drop(mt); // reused upload surfaces", SOURCE)
        self.assertLess(SOURCE.index("*raw_stored = bc_raw_copy_store"), SOURCE.index("static void copy_t2t(const p_copy_t2t"))

    @unittest.skipUnless(sys.platform == "darwin", "iOS SDK on Xcode runner")
    def test_ios_exact_copy_typecheck(self):
        cache = SOURCE[SOURCE.index("enum { BC_RAW_BUDGET"):SOURCE.index("static void tu_wrote(id o)")]
        declarations = r"""
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <stdatomic.h>
#include <os/lock.h>
typedef struct { int xoffset,yoffset,zoffset,width,height,depth; } NVNcopyRegion;
typedef struct { struct { unsigned format; } d; } tex_t;
typedef struct { const tex_t *src,*dst; unsigned flags; NVNcopyRegion sr,dr; } p_copy_t2t;
#define NVN_COPY_FLAGS_ENGINE_2D_BIT 1
#define MLOG(...) ((void)0)
extern int no_bc(void), gsb_target(const tex_t *);
extern uint64_t g_gsb_stores;
extern size_t arena_alloc(size_t, __strong id<MTLBuffer> *);
extern void gsb_store_buf(const tex_t *, unsigned,unsigned,unsigned,const NVNcopyRegion *,uint64_t,size_t,size_t);
"""
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "copy.m"
            source.write_text(declarations + cache + function("bc_raw_full_copy") + function("bc_raw_copy_store"))
            sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
            subprocess.run(["xcrun", "--sdk", "iphoneos", "clang", "-target", "arm64-apple-ios26.0",
                            "-isysroot", sdk, "-fobjc-arc", "-fsyntax-only", "-Werror=implicit-function-declaration",
                            str(source)], check=True)

    @unittest.skipUnless(sys.platform == "darwin", "Foundation / Metal SDK on Xcode runner")
    def test_object_identity_and_invalidation(self):
        cache = SOURCE[SOURCE.index("enum { BC_RAW_BUDGET"):SOURCE.index("static void tu_wrote(id o)")]
        run(r'''
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <stdatomic.h>
#include <os/lock.h>
#include <assert.h>
@interface FakeTexture : NSObject
@property(nonatomic,strong) id<MTLTexture> parentTexture;
@property(nonatomic) NSUInteger width, height, mipmapLevelCount, sampleCount;
@property(nonatomic) MTLTextureType textureType;
@end
@implementation FakeTexture
- (BOOL)conformsToProtocol:(Protocol *)p {
    return p == @protocol(MTLTexture) || [super conformsToProtocol:p];
}
@end
''' + cache + r'''
static FakeTexture *make_tex(unsigned w, unsigned h) {
    FakeTexture *t=[FakeTexture new]; t.width=w; t.height=h;
    t.mipmapLevelCount=8; t.sampleCount=1; t.textureType=MTLTextureType2D;
    return t;
}
int main(void) {
    @autoreleasepool {
        FakeTexture *a=make_tex(128,128), *b=make_tex(64,64), *v=make_tex(128,128);
        v.parentTexture=(id<MTLTexture>)a;
        unsigned char raw[4096]={7};
        bc_raw_capture((id<MTLTexture>)a,1,0x4e,64,64,raw,sizeof raw);
        NvBcRawMip *r=bc_raw_get((id<MTLTexture>)a,1);
        assert(r && r->bytes.length==4096 && ((const char*)r->bytes.bytes)[0]==7);
        raw[0]=9; assert(((const char*)r->bytes.bytes)[0]==7);
        assert(!bc_raw_get((id<MTLTexture>)v,1));
        bc_raw_link((id<MTLTexture>)b,0,r);
        assert(bc_raw_get((id<MTLTexture>)b,0)==r);
        assert(atomic_load(&g_bc_raw_bytes)==4096 + BC_RAW_OVERHEAD);
        bc_raw_drop(v); assert(!bc_raw_get((id<MTLTexture>)a,1));
        assert(bc_raw_get((id<MTLTexture>)b,0)==r);
        bc_raw_drop(b); assert(!bc_raw_get((id<MTLTexture>)b,0));
        r=nil;
    }
    assert(atomic_load(&g_bc_raw_bytes)==0);
}
''', ("-fobjc-arc", "-framework", "Foundation", "-framework", "Metal"), "m")


if __name__ == "__main__":
    unittest.main()
