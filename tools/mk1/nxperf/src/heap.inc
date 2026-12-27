// Unreal's heap in a file. The host runs Unreal's allocator on a malloc zone of its own; its pages are the app's (about 1.3 GB in a battle), where iOS ends an app near 2.3 GB on a
// 4 GB phone. Pages of a mapped file are not counted, and iOS writes them out when it needs room, as with the rest of the game's memory (DM_GUEST_FILE).
// One mapping of U (64 KB) units. Below 48 KB: size classes in spans, a bitmap each, so a stale write of the game into freed memory never breaks a list here. Above: runs of units.
// What does not fit goes to the zone the host asked for. Tables are ordinary memory.
#define U 65536ull
#define MAXU 49152u                 // 3 GB
#define NCLS 44
#define NSH 8
#define NBIN 64
typedef struct span { struct span *next, *prev; uint32_t unit, nunits, cls, n, free, hint; uint8_t shard, listed; uint64_t map[64]; } span_t;
typedef struct { lock_t mu; span_t *head[NCLS]; } shard_t;
static uint8_t *g_a; static uint32_t g_nu; 
static uint32_t *g_len, *g_fn, *g_fp;       // per unit: run length at both ends of a free run and at the start of a used one; free lists
static uint8_t *g_st;                       // 0 inside, 1 free start/end, 2 large start, 3 in a span
static span_t **g_sp;
static uint32_t g_bin[NBIN]; static lock_t g_umu; static shard_t g_sh[NSH]; static uint32_t g_sizes[NCLS]; static uint8_t g_lut[3073]; static span_t *g_spfree;
#define NIL 0xffffffffu

static unsigned bin_of(uint32_t n) { if (n < 16) return n; unsigned l = 31 - (unsigned)__builtin_clz(n); unsigned b = 16 + (l - 4) * 4 + ((n >> (l - 2)) & 3); return b < NBIN ? b : NBIN - 1; }
static void run_link(uint32_t u, uint32_t n) {
    unsigned b = bin_of(n); g_len[u] = g_len[u + n - 1] = n; g_st[u] = g_st[u + n - 1] = 1;
    g_fp[u] = NIL; g_fn[u] = g_bin[b]; if (g_bin[b] != NIL) g_fp[g_bin[b]] = u; g_bin[b] = u;
}
static void run_unlink(uint32_t u) {
    uint32_t n = g_len[u]; unsigned b = bin_of(n);
    if (g_fp[u] != NIL) g_fn[g_fp[u]] = g_fn[u]; else g_bin[b] = g_fn[u];
    if (g_fn[u] != NIL) g_fp[g_fn[u]] = g_fp[u];
    g_st[u] = g_st[u + n - 1] = 0;
}
static uint32_t units_get(uint32_t n, uint8_t st) {   // the lowest fitting run of the smallest bin with one: keeps the file short
    uint32_t got = NIL; LOCK(&g_umu);
    for (unsigned b = bin_of(n); b < NBIN && got == NIL; b++)
        for (uint32_t u = g_bin[b]; u != NIL; u = g_fn[u]) if (g_len[u] >= n && (got == NIL || u < got)) got = u;
    if (got != NIL) {
        uint32_t have = g_len[got]; run_unlink(got); if (have > n) run_link(got + n, have - n);
        g_len[got] = n; g_st[got] = st;
    }
    UNLOCK(&g_umu); return got;
}
static void units_put(uint32_t u) {
    LOCK(&g_umu);
    uint32_t n = g_len[u]; g_st[u] = 0;
    if (u + n < g_nu && g_st[u + n] == 1) { uint32_t m = g_len[u + n]; run_unlink(u + n); n += m; }
    if (u && g_st[u - 1] == 1) { uint32_t m = g_len[u - 1]; run_unlink(u - m); u -= m; n += m; }
    run_link(u, n); UNLOCK(&g_umu);
}
static unsigned cls_of(uint64_t n) { if (n <= 48 * 1024) { unsigned c = g_lut[(n + 15) >> 4]; return c; } return NCLS; }
static void sh_link(shard_t *s, span_t *p) { p->prev = 0; p->next = s->head[p->cls]; if (p->next) p->next->prev = p; s->head[p->cls] = p; p->listed = 1; }
static void sh_unlink(shard_t *s, span_t *p) { if (p->prev) p->prev->next = p->next; else s->head[p->cls] = p->next; if (p->next) p->next->prev = p->prev; p->listed = 0; }
static span_t *span_new(unsigned c, unsigned sh) {
    uint32_t sz = g_sizes[c], nu = sz <= 8192 ? 1 : sz <= 16384 ? 2 : 6, n = (uint32_t)(nu * U / sz); if (n > 4096) n = 4096;
    LOCK(&g_umu); span_t *p = g_spfree; if (p) g_spfree = p->next; UNLOCK(&g_umu);
    if (!p && !(p = META(sizeof *p))) return 0;
    uint32_t u = units_get(nu, 3);
    if (u == NIL) { LOCK(&g_umu); p->next = g_spfree; g_spfree = p; UNLOCK(&g_umu); return 0; }
    p->unit = u; p->nunits = nu; p->cls = c; p->n = p->free = n; p->hint = 0; p->shard = (uint8_t)sh; p->listed = 0;
    for (unsigned i = 0; i < 64; i++) p->map[i] = i * 64 + 64 <= n ? ~0ull : i * 64 >= n ? 0 : (1ull << (n - i * 64)) - 1;   // set = free
    for (uint32_t i = 0; i < nu; i++) __atomic_store_n(&g_sp[u + i], p, __ATOMIC_RELEASE);
    return p;
}
static void *small_get(unsigned c) {
    unsigned sh = SHARD() % NSH; shard_t *s = &g_sh[sh]; LOCK(&s->mu);
    span_t *p = s->head[c];
    if (!p) { p = span_new(c, sh); if (!p) { UNLOCK(&s->mu); return 0; } sh_link(s, p); }
    uint32_t w = p->hint; while (!p->map[w]) w = (w + 1) & 63;
    unsigned b = (unsigned)__builtin_ctzll(p->map[w]); p->map[w] &= p->map[w] - 1; p->hint = w;
    if (!--p->free) sh_unlink(s, p);
    UNLOCK(&s->mu); return g_a + p->unit * U + (uint64_t)(w * 64 + b) * g_sizes[c];
}
static void small_put(span_t *p, uint8_t *q) {
    shard_t *s = &g_sh[p->shard]; uint32_t i = (uint32_t)((uint64_t)(q - (g_a + p->unit * U)) / g_sizes[p->cls]);
    LOCK(&s->mu);
    if (i >= p->n || (p->map[i >> 6] >> (i & 63)) & 1) { UNLOCK(&s->mu); return; }   // freed twice
    p->map[i >> 6] |= 1ull << (i & 63); if (!p->free++) sh_link(s, p); if ((i >> 6) < p->hint) p->hint = i >> 6;
    if (p->free == p->n && (p->prev || p->next)) {   // empty, and not the only one of its class here
        sh_unlink(s, p); uint32_t u = p->unit;
        for (uint32_t k = 0; k < p->nunits; k++) __atomic_store_n(&g_sp[u + k], (span_t *)0, __ATOMIC_RELEASE);
        units_put(u); LOCK(&g_umu); p->next = g_spfree; g_spfree = p; UNLOCK(&g_umu);
    }
    UNLOCK(&s->mu);
}
static inline bool ours(const void *q) { return g_a && (uint64_t)((const uint8_t *)q - g_a) < g_nu * U; }
static uint64_t h_size(const void *q) {
    uint32_t u = (uint32_t)((uint64_t)((const uint8_t *)q - g_a) / U); span_t *p = __atomic_load_n(&g_sp[u], __ATOMIC_ACQUIRE);
    return p ? g_sizes[p->cls] : g_st[u] == 2 ? g_len[u] * U : 0;
}
static void *h_get(uint64_t al, uint64_t n) {
    if (al > U || n > (uint64_t)g_nu * U) return 0;
    unsigned c = cls_of(n); if (al > 16) while (c < NCLS && g_sizes[c] % al) c++;
    void *q = c < NCLS ? small_get(c) : 0; if (q) return q;
    uint32_t u = units_get((uint32_t)((n + U - 1) / U), 2); return u == NIL ? 0 : g_a + u * U;
}
static void h_put(void *q) {
    uint32_t u = (uint32_t)((uint64_t)((uint8_t *)q - g_a) / U); span_t *p = __atomic_load_n(&g_sp[u], __ATOMIC_ACQUIRE);
    if (p) small_put(p, q); else if (g_st[u] == 2 && !((uint64_t)((uint8_t *)q - g_a) % U)) units_put(u);
}
static bool h_init(uint8_t *a, uint32_t nu) {
    unsigned c = 0; for (uint32_t s = 16; s <= 128; s += 16) g_sizes[c++] = s;
    for (uint32_t b = 128; b < 32768; b *= 2) for (uint32_t k = 5; k <= 8; k++) g_sizes[c++] = b * k / 4;
    g_sizes[c++] = 40960; g_sizes[c++] = 49152; while (c < NCLS) { g_sizes[c] = 49152; c++; }
    for (unsigned i = 0, k = 0; i <= 3072; i++) { while (g_sizes[k] < i * 16) k++; g_lut[i] = (uint8_t)k; }
    g_len = META(nu * 4ull); g_fn = META(nu * 4ull); g_fp = META(nu * 4ull); g_st = META(nu + 1ull); g_sp = META(nu * 8ull);
    if (!g_len || !g_fn || !g_fp || !g_st || !g_sp) return false;
    for (unsigned i = 0; i < NBIN; i++) g_bin[i] = NIL;
    g_nu = nu; run_link(0, nu); __atomic_store_n(&g_a, a, __ATOMIC_RELEASE); return true;
}
