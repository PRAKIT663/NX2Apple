#!/usr/bin/env python3
"""Make the GL layer (dm/gfx/gl/hle_gl.m) work on a GPU with no BC texture formats (every iPhone).
BC1-3 (DXT1/3/5) are decoded to RGBA8 when uploaded; any other BC format makes no texture (a log line)
instead of Metal's descriptor assertion. Macs (BC supported) are untouched. Every edit is anchored on
exact text that must occur exactly once, so a source that differs stops the build with the anchor named."""
import re, sys
from pathlib import Path

path = Path(sys.argv[1])
src = path.read_text(encoding="utf-8")
MARK = "g_bc_ok"
if MARK in src:
    sys.exit(f"{path}: already patched")

def once(text, anchor):
    n = text.count(anchor)
    if n != 1:
        sys.exit(f"{path}: anchor found {n} times (need 1): {anchor.strip()[:90]!r}")

def edit(text, anchor, new):
    once(text, anchor)
    return text.replace(anchor, new)

# 1. the flag, next to the device
src = edit(src, "static id<MTLDevice> g_dev;\n",
           "static id<MTLDevice> g_dev;\nstatic int g_bc_ok = 1;   // the GPU samples BC1-7 textures (a Mac); an iPhone's does not: BC1-3 are decoded on upload\n")

# 2. set at start-up
src = edit(src, "        g_dev = (__bridge id<MTLDevice>)mtl_device_classic();\n",
           "        g_dev = (__bridge id<MTLDevice>)mtl_device_classic();\n"
           "        g_bc_ok = g_dev.supportsBCTextureCompression ? 1 : 0;\n"
           "        if (!g_bc_ok) GLOG(\"no BC texture formats on this GPU: BC1-3 are decoded to RGBA8 on upload, other BC formats get no texture\");\n")

# 3. the decoder and the format helpers, after the format table
DECODER = r'''// BC1-3 (DXT1/3/5) blocks to RGBA8, for a GPU with no BC formats (every iPhone): decoded on upload, the texture stored as RGBA8.
// kind: 1 = DXT1 (8-byte blocks), 2 = DXT3, 3 = DXT5 (16-byte blocks); opaque: DXT1 without alpha. sp: bytes per row of blocks, dp: bytes per row of the output
static void bc_565(uint16_t c, uint8_t *o) {
    unsigned r = c >> 11, g = (c >> 5) & 63, b = c & 31;
    o[0] = (uint8_t)(r << 3 | r >> 2); o[1] = (uint8_t)(g << 2 | g >> 4); o[2] = (uint8_t)(b << 3 | b >> 2);
}
static void bc_decode_blocks(int kind, int opaque, const uint8_t *src, size_t sp, uint32_t w, uint32_t h, uint8_t *dst, size_t dp) {
    size_t bsz = kind == 1 ? 8 : 16;
    for (uint32_t by = 0; by < (h + 3) / 4; by++) for (uint32_t bx = 0; bx < (w + 3) / 4; bx++) {
        const uint8_t *b = src + (size_t)by * sp + (size_t)bx * bsz, *cb = b + (kind == 1 ? 0 : 8);
        uint16_t c0 = (uint16_t)(cb[0] | cb[1] << 8), c1 = (uint16_t)(cb[2] | cb[3] << 8);
        int four = kind != 1 || c0 > c1;   // DXT3 / DXT5 colours always have four entries
        uint8_t pal[4][4];
        bc_565(c0, pal[0]); bc_565(c1, pal[1]);
        for (int i = 0; i < 3; i++) {
            if (four) { pal[2][i] = (uint8_t)((2 * pal[0][i] + pal[1][i]) / 3); pal[3][i] = (uint8_t)((pal[0][i] + 2 * pal[1][i]) / 3); }
            else { pal[2][i] = (uint8_t)((pal[0][i] + pal[1][i]) / 2); pal[3][i] = 0; }
        }
        pal[0][3] = pal[1][3] = pal[2][3] = 255; pal[3][3] = four || opaque ? 255 : 0;
        uint32_t cbits = (uint32_t)cb[4] | (uint32_t)cb[5] << 8 | (uint32_t)cb[6] << 16 | (uint32_t)cb[7] << 24;
        uint8_t at[8] = {0}; uint64_t abits = 0;
        if (kind == 3) {
            unsigned a0 = b[0], a1 = b[1];
            at[0] = (uint8_t)a0; at[1] = (uint8_t)a1;
            if (a0 > a1) for (unsigned i = 2; i < 8; i++) at[i] = (uint8_t)(((8 - i) * a0 + (i - 1) * a1) / 7);
            else { for (unsigned i = 2; i < 6; i++) at[i] = (uint8_t)(((6 - i) * a0 + (i - 1) * a1) / 5); at[6] = 0; at[7] = 255; }
            for (int i = 0; i < 6; i++) abits |= (uint64_t)b[2 + i] << (8 * i);
        }
        for (uint32_t y = 0; y < 4; y++) for (uint32_t x = 0; x < 4; x++) {
            uint32_t px = bx * 4 + x, py = by * 4 + y;
            if (px >= w || py >= h) continue;
            unsigned i = y * 4 + x;
            uint8_t *o = dst + (size_t)py * dp + (size_t)px * 4;
            const uint8_t *c = pal[(cbits >> (2 * i)) & 3];
            o[0] = c[0]; o[1] = c[1]; o[2] = c[2];
            o[3] = kind == 1 ? c[3] : kind == 2 ? (uint8_t)(((b[i >> 1] >> (4 * (i & 1))) & 15) * 17) : at[(abits >> (3 * i)) & 7];
        }
    }
}
// The BC kind a no-BC GPU decodes (1 DXT1, 2 DXT3, 3 DXT5), 0 for any other format
static int bc_kind(int f) {
    switch (f) {
        case F_BC1_RGB: case F_BC1: case F_BC1_SRGB: return 1;
        case F_BC2: case F_BC2_SRGB: return 2;
        case F_BC3: case F_BC3_SRGB: return 3;
        default: return 0;
    }
}
// The Metal format a texture of GL format f is stored in: its own, or RGBA8 for BC1-3 on a GPU with no BC formats
static MTLPixelFormat tex_pf(int f) {
    if (g_bc_ok || !bc_kind(f)) return g_fmt[f].pf;
    return f == F_BC1_SRGB || f == F_BC2_SRGB || f == F_BC3_SRGB ? MTLPixelFormatRGBA8Unorm_sRGB : MTLPixelFormatRGBA8Unorm;
}
'''
src = edit(src, "static size_t fmt_pitch(int f, uint32_t w) {", DECODER + "static size_t fmt_pitch(int f, uint32_t w) {")

# 4. tex_make: the stored format, and no assertion for a BC format nobody can decode
src = edit(src, "        td.pixelFormat = m->pf; td.width = t->w;", "        td.pixelFormat = tex_pf(t->fmt); td.width = t->w;")
src = edit(src, "    const fmt_t *m = &g_fmt[t->fmt];\n    @autoreleasepool {\n        MTLTextureDescriptor *td = [MTLTextureDescriptor new];\n",
           "    const fmt_t *m = &g_fmt[t->fmt];\n"
           "    if (!g_bc_ok && m->kind == K_BLOCK && !bc_kind(t->fmt)) {   // Metal asserts on a BC descriptor here: no texture instead\n"
           "        RED1(\"texture %ux%u %s: this GPU has no BC formats and only BC1-3 are decoded\", t->w, t->h, m->name);\n"
           "        t->made = 1; return 0;\n"
           "    }\n"
           "    @autoreleasepool {\n        MTLTextureDescriptor *td = [MTLTextureDescriptor new];\n")

# 5. tex_write: the blocks are decoded first when the texture is RGBA8
src = edit(src, "static void tex_write(tex_t *t, int face, int lv, uint32_t x, uint32_t y, uint32_t z, uint32_t w, uint32_t h, const void *data, size_t pitch) {\n    g_n_up++;\n    size_t rows = fmt_rows(t->fmt, h);\n",
           "static void tex_write_rows(tex_t *t, int face, int lv, uint32_t x, uint32_t y, uint32_t z, uint32_t w, uint32_t h, const void *data, size_t pitch, size_t rows) {\n    g_n_up++;\n")
WRAPPER = '''static void tex_write(tex_t *t, int face, int lv, uint32_t x, uint32_t y, uint32_t z, uint32_t w, uint32_t h, const void *data, size_t pitch) {
    int kind = g_bc_ok ? 0 : bc_kind(t->fmt);
    if (!kind) { tex_write_rows(t, face, lv, x, y, z, w, h, data, pitch, fmt_rows(t->fmt, h)); return; }
    size_t dp = (size_t)w * 4;   // the texture is RGBA8 (tex_pf): the blocks given are decoded, whole or the part of a level
    uint8_t *rgba = malloc(dp * h);
    if (!rgba) return;
    bc_decode_blocks(kind, t->fmt == F_BC1_RGB, (const uint8_t *)data, pitch, w, h, rgba, dp);
    tex_write_rows(t, face, lv, x, y, z, w, h, rgba, dp, h);
    free(rgba);
}
'''
src = edit(src, "static int tex_image_cube_face(GLenum target) {", WRAPPER + "static int tex_image_cube_face(GLenum target) {")

path.write_text(src, encoding="utf-8")
print(f"{path}: patched (BC1-3 decoded to RGBA8 on a GPU with no BC formats)")
