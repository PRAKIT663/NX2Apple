// FC 27 without BC (A16): what the GPU itself writes into a compressed texture. The host keeps BC1-3 as ASTC and BC4/5 decompressed, and three writes went wrong there, all of them right on a
// GPU with BC. Shirts and arms, which the game puts together and compresses while it runs, showed white and coloured squares.
//  1. A buffer copied into a compressed texture was converted by the CPU while the frame was still being encoded: blocks a compute shader writes in that same frame were not there yet.
//  2. Blocks written through an uncompressed texture over the same storage never reached the compressed one (bcp_on was off without BC).
//  3. A copy between two compressed textures did not reach the destination's storage, so the next upload from there, or another texture made on it, brought old bytes back.
// All three run on the GPU now, in the game's order. DM_NVN_NOBC_GPU=0 turns them off.
static const char k_nobc_msl[] =
@MSL@;
static int nobc_gpu(void) {
    static int on = -1;
    if (on < 0) { const char *e = getenv("DM_NVN_NOBC_GPU"); on = no_bc() && !(e && !strcmp(e, "0")); if (no_bc()) MLOG("[nobc] compressed textures the GPU writes: converted on the GPU %s", on ? "on" : "off (DM_NVN_NOBC_GPU=0)"); }
    return on;
}
static id<MTLComputePipelineState> nobc_pso(int which) {   // 0 dsw, 1 bcu
    static id<MTLComputePipelineState> ps[2]; static int failed;
    if (!ps[0] && !failed) {
        NSError *e = nil; id<MTLLibrary> lib = [g_dev newLibraryWithSource:@(k_nobc_msl) options:nil error:&e];
        id<MTLFunction> a = [lib newFunctionWithName:@"dsw"], b = [lib newFunctionWithName:@"bcu"];
        ps[1] = b ? [g_dev newComputePipelineStateWithFunction:b error:&e] : nil;
        ps[0] = a && ps[1] ? [g_dev newComputePipelineStateWithFunction:a error:&e] : nil;
        if (!ps[0]) { failed = 1; MLOG("[RED] [nobc] cannot create the pipelines: %s", e.localizedDescription.UTF8String); }
    }
    return failed ? nil : ps[which];
}
static uint64_t g_nobc_n[4], g_nobc_miss;   // buffer copies, alias writes, compressed copies stored, writes left out
static void nobc_note(int k, const tex_t *t, unsigned level, uint32_t w, uint32_t h) {
    static const char *const what[3] = {"buffer copy", "write through an uncompressed texture", "copy between compressed textures stored"};
    uint64_t n = ++g_nobc_n[k];
    if (n <= 6 || !(n & (n - 1))) MLOG("[nobc] %s: %llu so far, now %ux%u of ser=%llu (%ux%u format %#x) level %u, frame %llu", what[k], (unsigned long long)n, w, h, (unsigned long long)t->serial, t->d.width, t->d.height, t->d.format,
                                       level, (unsigned long long)atomic_load(&g_cur_frame));
}
static void nobc_miss(const char *what, const tex_t *t, unsigned level) {
    uint64_t n = ++g_nobc_miss;
    if (n <= 12 || !(n & (n - 1))) MLOG("[RED] [nobc] %s: ser=%llu (%ux%ux%u format %#x target %d) level %u, %llu so far", what, (unsigned long long)t->serial, t->d.width, t->d.height, t->d.depth, t->d.format, t->d.target, level, (unsigned long long)n);
}
// Whether the GPU can convert t's blocks into its host texture
static int nobc_can(const tex_t *t, id<MTLTexture> m) {
    if (!nobc_gpu() || !m || !nvn_fmt_bc(t->d.format) || mtl_fmt_block_bc(m.pixelFormat) || t->d.target == NVN_TEXTURE_TARGET_3D || m.textureType == MTLTextureType3D) return 0;
    if (is_astc4(m.pixelFormat)) return bca_pso() != nil;
    int f = bcd_fmt(t->d.format);
    return f && mtl_pf_bytes(m.pixelFormat) == (size_t)(f < 4 ? 4 : f < 6 ? 1 : 2) && nobc_pso(1) != nil;
}
// The BC blocks at GPU address src (row bytes a block row) into w x h texels of the host texture at x, y (whole blocks), in command order
static void nobc_put(const tex_t *t, id<MTLTexture> m, unsigned level, unsigned slice, uint32_t x, uint32_t y, uint32_t w, uint32_t h, uint64_t src, size_t row) {
    int astc = is_astc4(m.pixelFormat), f = bcd_fmt(t->d.format);
    uint32_t nx = (w + 3) / 4, ny = (h + 3) / 4;
    size_t pitch = astc ? (size_t)nx * 16 : (size_t)w * (f < 4 ? 4 : f < 6 ? 1 : 2), size = pitch * (astc ? ny : h);
    id<MTLBuffer> ob, pb; size_t oo = arena_alloc(size, &ob), po = arena_alloc(32, &pb);
    uint32_t *p = (uint32_t *)((uint8_t *)pb.contents + po);
    if (astc) { uint32_t pf; int kind = 0; nvn_bc_astc_fmt((uint32_t)t->d.format, &pf, &kind); p[0] = 0; p[1] = (uint32_t)row; p[2] = 0; p[3] = (uint32_t)pitch; p[4] = nx; p[5] = ny; p[6] = (uint32_t)kind; }
    else { p[0] = (uint32_t)row; p[1] = w; p[2] = h; p[3] = (uint32_t)f; p[4] = (uint32_t)pitch; }
    id<MTL4ComputeCommandEncoder> e = dispatch_enc(); enc_c_pso(e, astc ? bca_pso() : nobc_pso(1));
    enc_c_args(e, src, 0); enc_c_args(e, pb.gpuAddress + po, 1); enc_c_args(e, ob.gpuAddress + oo, 2);
    enc_c_dispatch(e, MTLSizeMake((nx + 7) / 8, (ny + 7) / 8, 1), MTLSizeMake(8, 8, 1));
    enc_b_copy_buffer_texture(blit(), ob, oo, pitch, size, MTLSizeMake(w, h, 1), m, slice, level, MTLOriginMake(x, y, 0));
}
// Bytes of t's storage, linear, in the frame arena: the region's blocks, the first at byte pad of each row. 0 when they cannot be taken
static int nobc_raw(const tex_t *t, const gsb_geo *g, unsigned n, uint32_t pad, uint64_t *addr, size_t *pitch, size_t *img) {
    id<MTLComputePipelineState> ps = nobc_pso(0); if (!ps) return 0;
    uint64_t va = (uint64_t)(uintptr_t)t->mem, pt = 0, pg = 0, lo = 0; void *pbuf; uint64_t poff;
    if (nvn_sparse_pool(t->pool)) {
        uint64_t span = (g->level + 1 < (t->d.levels ? t->d.levels : 1u) ? nvn_tex_level_offset(&t->d, g->level + 1) : t->L.layer_size) - nvn_tex_level_offset(&t->d, g->level);
        lo = g->base; uint64_t hi = MIN(g->base + (g->d3 ? 0 : (uint64_t)(n - 1) * g->layer_stride) + span, t->L.size);
        if ((va & 15) || hi <= lo) return 0;
        uint64_t np = sp_pages_n(va + lo, hi - lo); const uint8_t **ph = malloc((size_t)np * sizeof *ph); if (!ph) return 0;
        id<MTLBuffer> tb; size_t to = arena_alloc((size_t)np * 8, &tb); uint64_t *e = (uint64_t *)((uint8_t *)tb.contents + to);
        int ok = nvn_sparse_pages(t->pool, (va + lo) & ~0xFFFull, np << 12, ph);
        for (uint64_t i = 0; ok && i < np;) {
            if (!ph[i]) { e[i++] = 0; continue; }
            uint64_t j = i + 1, a; while (j < np && ph[j] == ph[j - 1] + 0x1000) j++;
            if (mtl_gpu_addr((uint64_t)(uintptr_t)ph[i], (j - i) << 12, &pbuf, &poff, &a)) { for (uint64_t k = i; k < j; k++) e[k] = a + ((k - i) << 12); i = j; continue; }
            for (; ok && i < j; i++) { ok = mtl_gpu_addr((uint64_t)(uintptr_t)ph[i], 0x1000, &pbuf, &poff, &a); e[i] = a; }
        }
        free(ph); if (!ok) return 0;
        pt = pg = tb.gpuAddress + to;
    } else if (!mtl_gpu_addr(va, t->L.size, &pbuf, &poff, &pg)) return 0;
    size_t wb = g->xb1 - g->xb0; *pitch = (pad + wb + 15) & ~(size_t)15; *img = *pitch * g->rows;
    id<MTLBuffer> ob, qb; size_t oo = arena_alloc(*img * n, &ob), qo = arena_alloc(112, &qb);
    struct { uint64_t base, pitch, img, layer_stride, pt, va, pt_pg; uint32_t x0, x1, y0, rows, th, gobs_x, gob2, td, z0, blocks_y, d3, lin, pad, pad2; } *p = (void *)((uint8_t *)qb.contents + qo);
    _Static_assert(sizeof *p == 112, "the kernel's struct R");
    *p = (typeof(*p)){g->base, *pitch, *img, g->layer_stride, pt, va, (va + lo) >> 12, g->xb0, g->xb1, g->by0, g->rows, g->th, g->gobs_x, (uint32_t)nvn_gob_order(&t->d), g->td, g->z0, g->blocks_y, g->d3, g->lin, pad, 0};
    id<MTL4ComputeCommandEncoder> e = dispatch_enc(); enc_c_pso(e, ps);
    enc_c_args(e, pg, 0); enc_c_args(e, ob.gpuAddress + oo, 1); enc_c_args(e, qb.gpuAddress + qo, 2);
    uint32_t nx = (g->xb1 - (g->xb0 & ~15u) + 15) / 16;
    enc_c_dispatch(e, MTLSizeMake((nx + 31) / 32, g->rows, n), MTLSizeMake(32, 1, 1));
    *addr = ob.gpuAddress + oo; return 1;
}
// After a copy between two compressed textures: the source's blocks, from its storage, into the destination's. 1 = done here (gsb_store, which would take them from the host texture, has nothing to do)
static int nobc_store_copy(const p_copy_t2t *c, unsigned level, unsigned first) {
    const tex_t *s = c->src, *d = c->dst;
    if (!nobc_gpu() || !nvn_fmt_bc(d->d.format) || !nvn_fmt_bc(s->d.format) || s->d.target == NVN_TEXTURE_TARGET_3D || d->d.target == NVN_TEXTURE_TARGET_3D) return 0;
    if (!nobc_target(d)) return 0;
    if (!nobc_target(s)) { nobc_miss("a compressed copy whose source has no storage to read is not stored", d, level); return 1; }
    if (c->sr.width != c->dr.width || c->sr.height != c->dr.height || (c->sr.depth ? c->sr.depth : 1) != (c->dr.depth ? c->dr.depth : 1)) return 0;
    unsigned sl = c->has_sv && c->sv.set_levels ? c->sv.base_level : 0, n = (unsigned)(c->sr.depth ? c->sr.depth : 1);
    unsigned ss = (c->has_sv && c->sv.set_layers ? c->sv.min_layer : 0) + (unsigned)c->sr.zoffset;
    gsb_geo gs, gd; uint64_t a; size_t pitch, img;
    if (gsb_geom(s, sl, ss, n, &c->sr, &gs) || gsb_geom(d, level, first, n, &c->dr, &gd) || gs.bpb != gd.bpb || gs.xb1 - gs.xb0 != gd.xb1 - gd.xb0 || gs.rows != gd.rows
        || !nobc_raw(s, &gs, n, gd.xb0 & 15u, &a, &pitch, &img)) { nobc_miss("a compressed copy is not stored", d, level); return 1; }
    gsb_swz(d, &gd, n, a, pitch, img);
    nobc_note(2, d, level, (uint32_t)gd.tw, (uint32_t)gd.tth);
    return 1;
}
// Blocks written into `from`, the uncompressed texture over t's storage, go into t's host texture and into the storage
static int nobc_alias(id<MTLTexture> from, unsigned level, unsigned slice, NSUInteger bx, NSUInteger by, NSUInteger nx, NSUInteger ny, const tex_t *t, id<MTLTexture> m) {
    int bw, bh, bpb = nvn_fmt_bpb(t->d.format, &bw, &bh);
    if (!nobc_can(t, m) || mtl_pf_bytes(from.pixelFormat) != (size_t)bpb || level >= from.mipmapLevelCount || level >= m.mipmapLevelCount) { nobc_miss("blocks written through an uncompressed texture stay out", t, level); return 0; }
    uint32_t lw = MAX(t->d.width >> level, 1u), lh = MAX(t->d.height >> level, 1u);
    NSUInteger ex = MIN((NSUInteger)(lw + 3) / 4, MAX(from.width >> level, (NSUInteger)1)), ey = MIN((NSUInteger)(lh + 3) / 4, MAX(from.height >> level, (NSUInteger)1));
    if (bx >= ex || by >= ey) return 1;
    nx = MIN(nx, ex - bx); ny = MIN(ny, ey - by); if (!nx || !ny) return 1;
    size_t row = nx * (size_t)bpb, img = row * ny; id<MTLBuffer> ab; size_t ao = arena_alloc(img, &ab);
    enc_b_copy_texture_buffer(blit(), from, slice, level, MTLOriginMake(bx, by, 0), MTLSizeMake(nx, ny, 1), ab, ao, row, img);
    uint32_t x = (uint32_t)bx * 4, y = (uint32_t)by * 4, w = MIN((uint32_t)nx * 4, lw - x), h = MIN((uint32_t)ny * 4, lh - y);
    nobc_put(t, m, level, slice, x, y, w, h, ab.gpuAddress + ao, row);
    gsb_store_buf(t, level, slice, 1, &(NVNcopyRegion){(int)x, (int)y, 0, (int)w, (int)h, 1}, ab.gpuAddress + ao, row, img);
    nobc_note(1, t, level, w, h);
    return 1;
}

