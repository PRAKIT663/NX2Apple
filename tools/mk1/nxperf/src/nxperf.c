// NxPerf: smoothness and memory options for games built with NxNative. One binary for every game: what differs per game is in g_p, which port.py finds in the IPA and fills in.
// A place that is 0 was not found, and its option does nothing.
//  DM_PF_3D        auto | 50..100 : percent of the game's own 3D size (Unreal r.ScreenPercentage). auto = 75 below 5 GB of memory, else 85
//  DM_PF_LIGHT     0 | 1 | 2      : the 3D picture darker (r.Color.Mid / Max). Mid is half of Max, always: the curve is a square one, and any bend sends very bright colours below 0
//  DM_PF_COOL      1 | 0          : at 60 fps, a phone too hot to keep it gets a steady 30 for a while (pace)
//  DM_PF_TEX_POOL  auto | 0 | MB  : most memory Unreal streams textures into (r.Streaming.PoolSize), lowered only. auto = 160 below 5 GB, else 0 (the game's own)
//  DM_PF_GHOST     auto | 0..2    : 1 (auto) = temporal AA keeps less of the frames before and motion blur is off; 2 = FXAA in its place; 0 = as the game has it
//  DM_PF_BLOOM     1 | 0          : 0 = no glow around bright things
//  DM_PF_HEAP      auto | 1 | 0   : Unreal's own heap in a file (heap.inc). auto = below 5 GB, and there only what no longer fits; 1 = all; 0 = none
// Memory switches of the host are set below 5 GB only, and never over a value already there.
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
typedef struct { uint32_t magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, reserved; } mh64;
typedef struct { uint32_t cmd, cmdsize; } lc;
extern uint32_t _dyld_image_count(void);
extern const mh64 *_dyld_get_image_header(uint32_t);
extern uint32_t mach_task_self_;
extern int vm_read_overwrite(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t *);
extern char *getenv(const char *); extern int setenv(const char *, const char *, int); extern int atoi(const char *);
extern int sysctlbyname(const char *, void *, size_t *, void *, size_t);
extern int pthread_create(void **, const void *, void *(*)(void *), void *); extern int pthread_detach(void *);
extern int usleep(uint32_t); extern int dprintf(int, const char *, ...); extern int strcmp(const char *, const char *); extern int memcmp(const void *, const void *, size_t);

typedef struct { uint32_t v; } lock_t;
extern void os_unfair_lock_lock(lock_t *), os_unfair_lock_unlock(lock_t *);
extern void *calloc(size_t, size_t), *pthread_self(void), *memcpy(void *, const void *, size_t); extern int snprintf(char *, size_t, const char *, ...);
extern void *mmap(void *, size_t, int, int, int, int64_t); extern int munmap(void *, size_t), close(int), unlink(const char *), ftruncate(int, int64_t), getpid(void);
extern int open_dprotected_np(const char *, int, int, int, ...);
typedef struct { uint32_t bsize; int32_t iosize; uint64_t blocks, bfree, bavail; uint8_t rest[4096]; } fs_t; extern int fstatfs(int, fs_t *);
extern void *malloc_create_zone(size_t, unsigned), *malloc_zone_malloc(void *, size_t), *malloc_zone_memalign(void *, size_t, size_t), *malloc_zone_realloc(void *, void *, size_t);
extern void malloc_zone_free(void *, void *); extern size_t malloc_size(const void *), malloc_good_size(size_t);
#define LOCK os_unfair_lock_lock
#define UNLOCK os_unfair_lock_unlock
#define META(n) calloc(1, n)
#define SHARD() ((unsigned)(((uint64_t)(uintptr_t)pthread_self() >> 12) * 0x9e3779b1u >> 16))
#include "heap.inc"

// Places in the app count from its start, places in the game from its main module.
typedef struct {
    char magic[16]; uint8_t uuid[16];
    uint64_t nmod, mods, prep, mod_base, mod_stride, fps_target, presents;
    uint64_t screen, pool, aa, taaw, mbq, bloom, mid, max;   // Unreal's console variables
} prof_t;
__attribute__((used, section("__DATA,__nxprof"))) volatile prof_t g_p = { "NXPERF PROFILE1", {0}, 0,0,0,0,0,0,0, 0,0,0,0,0,0,0,0 };
enum { CV_REF = 0x10 };
static uint64_t g_exe; static bool g_low;

static bool rd(uint64_t a, void *to, uint64_t n) {
    uint64_t got = 0;
    return a >= 0x4000 && !vm_read_overwrite(mach_task_self_, a, n, (uint64_t)(uintptr_t)to, &got) && got == n;
}
static uint64_t find_app(void) {
    for (uint32_t i = 0, n = _dyld_image_count(); i < n; i++) {
        const mh64 *h = _dyld_get_image_header(i);
        if (!h || h->magic != 0xfeedfacf || h->filetype != 2) continue;
        const lc *c = (const lc *)(h + 1);
        for (uint32_t k = 0; k < h->ncmds; k++, c = (const lc *)((const char *)c + c->cmdsize))
            if (c->cmd == 0x1b) return memcmp(c + 1, (const void *)g_p.uuid, 16) ? 0 : (uint64_t)(uintptr_t)h;
    }
    return 0;
}
static uint64_t game_main(void) {
    int32_t n = 0; uint64_t m = 0, base = 0; char name[5];
    if (!rd(g_exe + g_p.nmod, &n, 4) || n < 1 || n > 64 || !rd(g_exe + g_p.mods, &m, 8) || !m) return 0;
    for (int i = 0; i < n; i++, m += g_p.mod_stride)
        if (rd(m, name, 5) && !memcmp(name, "main", 5)) return rd(m + g_p.mod_base, &base, 8) ? base : 0;
    return 0;
}
// A cvar's two values (game thread, render thread); 0 until the game has made it
static uint64_t cvar(uint64_t base, uint64_t off, void *two) {
    uint64_t p = 0;
    return off && rd(base + off + CV_REF, &p, 8) && p && !(p & 3) && rd(p, two, 8) ? p : 0;
}
static void put(uint64_t p, uint32_t v) {
    if (g_p.prep) ((void (*)(uint64_t, uint64_t))(uintptr_t)(g_exe + g_p.prep))(p, 8);   // as the host does before it writes game memory
    ((volatile uint32_t *)(uintptr_t)p)[0] = v; ((volatile uint32_t *)(uintptr_t)p)[1] = v;
}
static int choice(const char *name, int low, int high) {
    const char *e = getenv(name);
    return e && *e >= '0' && *e <= '9' ? atoi(e) : g_low ? low : high;
}
// What to write for the game's current value; false = leave it. base: the game's own, kept apart from what was written here.
static bool want_screen(float cur, int pct, float *base, float *last, float *out) {
    if (!(cur >= 0.0f && cur <= 400.0f)) return false;
    if (cur != *last) *base = cur > 0.0f ? cur : 100.0f;
    float v = *base * (float)pct / 100.0f; if (v < 40.0f) v = 40.0f;   // below that the game's own upscaler has too little to work with
    if (v >= *base || v == cur) return false;
    *last = *out = v; return true;
}
static bool want_pool(int cur, int mb, int *out) {
    if (cur < -1 || cur > 65536 || (cur > 0 && cur <= mb)) return false;
    *out = mb; return true;
}
// Heat takes the processor from 3.3 to 0.9 GHz: 60 fps becomes 50 to 56 of uneven length, and the game, which steps by a fixed time, slows with it. Then 30 it is, by the
// app's own frame lock (it reads its target at each present), and 60 is tried again after 90 s, 3 min, 6 min, 12 min.
typedef struct { uint64_t at, until, since, n; uint32_t hold, k; uint8_t fps[20]; bool capped; } pace_t;
static int pace(pace_t *p, uint64_t now, uint64_t presents, int target) {   // the target to set, or 0
    const uint64_t S = 1000000000ull;
    if (!p->at) { p->at = p->since = now; p->n = presents; return 0; }
    if (now - p->at < S) return 0;
    uint64_t f = ((presents - p->n) * S + (now - p->at) / 2) / (now - p->at); p->at = now; p->n = presents;
    if (p->capped) {
        if (now < p->until) return 0;
        p->capped = false; p->k = 0; p->since = now; return target == 30 ? 60 : 0;
    }
    if (target != 60) { p->k = 0; return 0; }
    if (f < 33 || f > 75) return 0;   // loading, a 30 fps scene, or the app was away
    p->fps[p->k++ % 20] = (uint8_t)f; if (p->k < 20) return 0;
    uint32_t sum = 0, slow = 0; for (int i = 0; i < 20; i++) { sum += p->fps[i]; slow += p->fps[i] < 59; }
    if (sum >= 57 * 20 || slow < 14) return 0;
    p->hold = now - p->since > 300 * S || !p->hold ? 90 : p->hold >= 360 ? 720 : p->hold * 2;
    p->capped = true; p->until = now + p->hold * S; return 30;
}
extern uint64_t clock_gettime_nsec_np(int);
static void *run(void *x) {
    (void)x;
    uint64_t base; int one[2]; while (!(base = game_main())) usleep(200000);
    for (int i = 0; g_p.pool ? !cvar(base, g_p.pool, one) : i < 150; i++) usleep(20000);   // the game runs: Play was pressed, so the launcher's choices are set
    int pct = choice("DM_PF_3D", 75, 85), mb = choice("DM_PF_TEX_POOL", 160, 0), gh = choice("DM_PF_GHOST", 1, 1), dim = !choice("DM_PF_BLOOM", 1, 1), nlog = 0, plog = 0;
    int light = choice("DM_PF_LIGHT", 0, 0), cool = choice("DM_PF_COOL", 1, 1); static pace_t pc;
    if (pct < 50 || pct > 100) pct = 100;
    if (mb && mb < 128) mb = 128;
    dprintf(2, "[nxperf] 3D size %d%% of the game's, texture pool %d MB (0 = the game's own), ghosting %d, darker %d, bloom %d, 30 fps when too hot %d\n", pct, mb, gh, light, !dim, cool);
    float own = 100.0f, last = -1.0f;
    int seen[2] = {-99, -99}, slog = 0;
    while (pct < 100 || mb || gh || dim || light || cool) {
        uint64_t p; float f[2], v; int d[2], w;
        for (int i = 0; i < 2; i++) if (cvar(base, i ? g_p.mbq : g_p.aa, d) && d[0] != seen[i]) {   // what the game chooses: 0 none, 1 FXAA, 2 temporal, 3 MSAA, 4 TSR
            seen[i] = d[0]; if (slog++ < 12) dprintf(2, "[nxperf] %s %d\n", i ? "r.MotionBlurQuality" : "r.AntiAliasingMethod", d[0]);
        }
        if (dim && (p = cvar(base, g_p.bloom, d)) && d[0] > 0 && d[0] <= 5) put(p, 0);
        if (light) {
            union { float f; uint32_t u; } max = { light >= 2 ? 0.75f : 0.875f }, mid = { max.f / 2 };
            if ((p = cvar(base, g_p.mid, f)) && f[0] == 0.5f) put(p, mid.u);
            if ((p = cvar(base, g_p.max, f)) && f[0] == 1.0f) put(p, max.u);
        }
        uint64_t shown; int fps;
        if (cool && g_p.presents && g_p.fps_target && rd(g_exe + g_p.presents, &shown, 8) && rd(g_exe + g_p.fps_target, &fps, 4) && (w = pace(&pc, clock_gettime_nsec_np(4), shown, fps))) {
            *(volatile int *)(uintptr_t)(g_exe + g_p.fps_target) = w;
            if (w == 30) dprintf(2, "[nxperf] too hot for 60 fps: 30 for %d s\n", (int)pc.hold); else dprintf(2, "[nxperf] 60 fps again\n");
        }
        if (gh) {
            union { float f; uint32_t u; } c = { 0.06f };
            if ((p = cvar(base, g_p.taaw, f)) && f[0] > 0.001f && f[0] < c.f) put(p, c.u);
            if ((p = cvar(base, g_p.mbq, d)) && d[0] > 0 && d[0] <= 4) put(p, 0);
            if (gh >= 2 && (p = cvar(base, g_p.aa, d)) && (d[0] == 2 || d[0] == 4)) put(p, 1);
        }
        if (pct < 100 && (p = cvar(base, g_p.screen, f)) && want_screen(f[0], pct, &own, &last, &v)) {
            union { float f; uint32_t u; } c = { v }; put(p, c.u);
            if (nlog++ < 8) dprintf(2, "[nxperf] r.ScreenPercentage %d -> %d\n", (int)f[0], (int)v);
        }
        if (mb && (p = cvar(base, g_p.pool, d)) && want_pool(d[0], mb, &w)) {
            put(p, (uint32_t)w);
            if (plog++ < 8) dprintf(2, "[nxperf] r.Streaming.PoolSize %d -> %d MB\n", d[0], w);
        }
        usleep(100000);
    }
    return 0;
}
__attribute__((constructor)) static void start(void) {
    uint64_t ram = 0; size_t n = sizeof ram;
    if (sysctlbyname("hw.memsize", &ram, &n, 0, 0)) ram = 0;
    g_low = ram && ram < (5ull << 30);
    if (!(g_exe = find_app())) return;   // another build of the app: the places above are not its
    if (g_low) {
        setenv("DM_GUEST_FILE", "1", 0); setenv("DM_MSL_LIB_COPY", "0", 0); setenv("DM_NVN_UPLOAD_SRC_MB", "32", 0); setenv("DM_MEMSTAT", "memstat.tsv", 0);
    }
    void *t; if (g_p.nmod && !pthread_create(&t, 0, run, 0)) pthread_detach(t);
}

// ---- Unreal's heap: the app's calls of the malloc zone it makes for it come here (its import table names these) ----
#define API __attribute__((visibility("default")))
static void *g_zone;
extern size_t os_proc_available_memory(void);
enum { BIG = 32768, ROOM_BIG = 850, ROOM_SMALL = 550 };   // MB left to the app's limit under which big / small blocks go to the file
static bool g_all; static uint32_t g_room = 1u << 20;
static bool spill(size_t n) { return g_a && (g_all || __atomic_load_n(&g_room, __ATOMIC_RELAXED) < (n >= BIG ? ROOM_BIG : ROOM_SMALL)); }
static void *watch(void *x) {   // measures the room, and leaves a line when the phone stood still
    (void)x; uint64_t told = 0;
    for (;;) {
        uint64_t t = clock_gettime_nsec_np(4); __atomic_store_n(&g_room, (uint32_t)(os_proc_available_memory() >> 20), __ATOMIC_RELAXED);
        usleep(50000); uint64_t e = clock_gettime_nsec_np(4), ms = (e - t) / 1000000;
        if (ms > 1000) dprintf(2, "[nxperf] stood still for %d ms, %d MB left to the limit\n", (int)ms, (int)g_room);
        if (e - told > 10000000000ull) {
            uint32_t used = 0; LOCK(&g_umu); for (uint32_t u = 0; u < g_nu; u += g_len[u] ? g_len[u] : 1) if (g_st[u] >= 2) used += g_len[u]; UNLOCK(&g_umu);
            told = e; dprintf(2, "[nxperf] heap: %d MB in the file, %d MB left to the limit\n", (int)(used * U >> 20), (int)g_room);
        }
    }
    return 0;
}
static void heap_open(void) {
    const char *dir = getenv("DM_GUEST_FILE_DIR"); char path[1100]; if (!dir || !*dir) dir = getenv("TMPDIR"); if (!dir || !*dir) return;
    snprintf(path, sizeof path, "%s/ueheap-%d.mem", dir, getpid()); unlink(path);
    int fd = open_dprotected_np(path, 0x1000b02, 3, 0, 0600);   // read / write, new, closed on exec; readable while the phone is locked, as the host's own files
    if (fd < 0) { dprintf(2, "[nxperf] Unreal heap: in memory (no file)\n"); return; }
    unlink(path);
    static fs_t fs; uint64_t avail = fstatfs(fd, &fs) ? 0 : fs.bavail * fs.bsize;
    static const uint32_t k_nu[] = {32768, 24576, 16384};   // 2, 1.5, 1 GB; more than that goes to memory
    for (unsigned i = 0; i < 3; i++) {
        uint64_t n = k_nu[i] * U; if (avail < n + (3ull << 30) || ftruncate(fd, (int64_t)n)) continue;
        uint8_t *m = mmap(0, n + U, 0, 0x1002, -1, 0); if (m == (void *)-1) continue;   // room, to line it up to a unit
        uint8_t *a = (uint8_t *)(((uint64_t)(uintptr_t)m + U - 1) & ~(U - 1));
        if (mmap(a, n, 3, 0x11, fd, 0) == a && h_init(a, k_nu[i])) { dprintf(2, "[nxperf] Unreal heap: %s in a file, up to %d MB\n", g_all ? "all" : "what no longer fits", (int)(n >> 20)); break; }
        munmap(m, n + U);
    }
    close(fd); if (!g_a) dprintf(2, "[nxperf] Unreal heap: in memory (%d MB free on the disk)\n", (int)(avail >> 20));
}
// The app makes the zone while its launcher is up; the first block is asked for after Play, when the choices are set and the game's own memory has its place.
static lock_t g_once; static int g_tried;
static void heap_ready(void) {
    LOCK(&g_once);
    if (!g_tried) {
        const char *e = getenv("DM_PF_HEAP"); g_all = e && *e == '1'; if (choice("DM_PF_HEAP", 1, 0)) heap_open();
        void *t; if (g_a && !pthread_create(&t, 0, watch, 0)) pthread_detach(t);
        __atomic_store_n(&g_tried, 1, __ATOMIC_RELEASE);
    }
    UNLOCK(&g_once);
}
static bool mine(void *z) { if (z != g_zone) return false; if (!__atomic_load_n(&g_tried, __ATOMIC_ACQUIRE)) heap_ready(); return true; }
API void *dbp_create(size_t n, unsigned f) {
    void *z = malloc_create_zone(n, f);
    if (!g_zone) g_zone = z;
    return z;
}
API void *dbp_malloc(void *z, size_t n) { void *q = mine(z) && spill(n) ? h_get(16, n) : 0; return q ? q : malloc_zone_malloc(z, n); }
API void *dbp_memalign(void *z, size_t al, size_t n) { void *q = mine(z) && spill(n) ? h_get(al, n) : 0; return q ? q : malloc_zone_memalign(z, al, n); }
API void dbp_free(void *z, void *q) { if (ours(q)) h_put(q); else malloc_zone_free(z, q); }
API size_t dbp_size(const void *q) { return ours(q) ? h_size(q) : malloc_size(q); }
API size_t dbp_good(size_t n) { return !g_a || n > (1ull << 40) ? malloc_good_size(n) : n <= 49152 ? g_sizes[g_lut[(n + 15) >> 4]] : (n + 16383) & ~16383ull; }
API void *dbp_realloc(void *z, void *q, size_t n) {
    if (!ours(q)) {
        void *r; size_t had; if (!q || z != g_zone || n < BIG || !spill(n) || !(r = h_get(U, n))) return malloc_zone_realloc(z, q, n);
        had = malloc_size(q); memcpy(r, q, had < n ? had : n); malloc_zone_free(z, q); return r;
    }
    uint64_t had = h_size(q); if (n <= had && n > had / 2) return q;
    void *r = dbp_malloc(z, n ? n : 1); if (!r) return n <= had ? q : 0;
    memcpy(r, q, had < n ? had : n); h_put(q); return r;
}

// ---- The speaker ----
#include "sound.inc"
extern int AudioUnitSetProperty(void *, uint32_t, uint32_t, uint32_t, const void *, uint32_t);
API int dbp_au_set(void *au, uint32_t id, uint32_t scope, uint32_t el, const void *v, uint32_t n) {
    if (id == 23 && n == 16 && v) {   // the render callback
        struct { render_t f; void *ref; } cb; memcpy(&cb, v, 16); snd_t *s = 0;
        for (int i = 0; i < 8 && !s; i++) if (g_snd[i].ref == cb.ref || !g_snd[i].ref) s = &g_snd[i];
        if (s && cb.f && cb.ref && g_exe) {
            s->ref = cb.ref; s->f = cb.f; s->g = 4.0f; s->at = 0; for (int i = 0; i < HELD; i++) s->held[i][0] = s->held[i][1] = 0;
            cb.f = render; cb.ref = s; dprintf(2, "[nxperf] speaker: loud peaks are limited, not cut\n"); return AudioUnitSetProperty(au, id, scope, el, &cb, 16);
        }
    }
    return AudioUnitSetProperty(au, id, scope, el, v, n);
}
