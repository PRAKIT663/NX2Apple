// Pirate Warriors 4: smaller textures for phones with little memory. The game copies its compressed textures (BC) with buffer copies into memory only the GPU uses, and each is kept in
// Metal beside the game's own pool: about 1.9 GB in a battle on an iPhone 15, where an iPhone 13 ends an app near 2 GB. Three quarters of a texture with levels is its first level, so
// with DM_TEX_HALF the host texture starts one level later (two for 2048 and up at the low setting) and the levels before that are not kept. The game's own numbers stay as they are: NVN
// level l is host level l - shift, which the views (tex_by_id), the copies and the first fill go by. A texture with one level (menus, letters, tables) is never touched, nor one the CPU
// writes (NvPkg), nor a format the GPU can render or store into.
// DM_TEX_HALF: 0 full, 1 half from 512 up, 2 low, auto (default) = low on a device with less than 5 GB of memory, else full.
static int half_mode(void) {
    static int v = -1;
    if (v < 0) {
        const char *e = getenv("DM_TEX_HALF"); uint64_t ram = NSProcessInfo.processInfo.physicalMemory;
        v = e && *e >= '0' && *e <= '2' ? *e - '0' : ram < (5ull << 30) ? 2 : 0;
        MLOG("[half] texture size: %s (DM_TEX_HALF=%s, %llu MB of memory)", v == 2 ? "low" : v ? "half" : "full", e && *e ? e : "unset", (unsigned long long)(ram >> 20));
    }
    return v;
}
static int half_kind(const tex_t *t) { return nvn_fmt_bc(t->d.format) && (t->d.target == NVN_TEXTURE_TARGET_2D || t->d.target == NVN_TEXTURE_TARGET_2D_ARRAY || t->d.target == 8 || t->d.target == 9) && t->d.samples <= 1; }
// How many levels the texture about to be made for t leaves out
static unsigned half_want(const tex_t *t) {
    int m = half_mode(); unsigned big = MAX(t->d.width, t->d.height), small = MIN(t->d.width, t->d.height), s;
    if (!m || !half_kind(t) || big < 512 || t->has_layout || (t->pool && nvn_sparse_pool(t->pool)) || (t->d.flags & (NVN_TEXTURE_FLAGS_SPARSE | NVN_TEXTURE_FLAGS_LINEAR | NVN_TEXTURE_FLAGS_LINEAR_RENDER_TARGET))) return 0;
    s = m == 2 && big >= 2048 ? 2 : 1;
    while (s && (t->d.levels <= s || (small >> s) < 4)) s--;
    return s;
}
// How many levels mt, the host texture of t, leaves out: read off its size, so a texture that shares another's (a shorter level chain, an sRGB twin) gives the right answer too
static unsigned half_shift(const tex_t *t, id<MTLTexture> mt) {
    if (!half_mode() || !mt || !half_kind(t)) return 0;
    NSUInteger w = mt.width, h = mt.height;
    if (w == t->d.width && h == t->d.height) return 0;
    for (unsigned s = 1; s <= 2; s++) if (MAX(t->d.width >> s, 1u) == w && MAX(t->d.height >> s, 1u) == h) return s;
    return 0;
}
static void half_note(const tex_t *t, unsigned s, id<MTLTexture> mt) {   // once in a while: what it made and about how much it left out
    static uint64_t n[2], kept, left; uint64_t b = mt.allocatedSize; n[s != 0]++; kept += b; if (s) left += b * (s == 2 ? 15 : 3);
    uint64_t k = n[0] + n[1]; if (k <= 3 || !(k & (k - 1)))
        MLOG("[half] compressed textures made: %llu full, %llu smaller; %llu MB made in all, about %llu MB left out; now ser=%llu %ux%ux%u format %#x levels %u pool %#x, shift %u", (unsigned long long)n[0], (unsigned long long)n[1],
             (unsigned long long)(kept >> 20), (unsigned long long)(left >> 20), (unsigned long long)t->serial, t->d.width, t->d.height, t->d.depth, t->d.format, t->d.levels, t->pool ? (unsigned)t->pool->flags : 0u, s);
}
static void half_miss(const char *what, const tex_t *t, unsigned level) {
    static uint64_t n; n++; if (n <= 8 || !(n & (n - 1))) MLOG("[half] left out: %s ser=%llu %ux%u format %#x level %u (%llu so far)", what, (unsigned long long)t->serial, t->d.width, t->d.height, t->d.format, level, (unsigned long long)n);
}
