/* Built freestanding for the actual ELF32 x86 test, and natively for iOS. */
typedef __UINT32_TYPE__ u32;

typedef struct {
    u32 lanes[4];
    double fp[2];
} Block;

typedef struct {
    u32 left[2];
    Block data;
    u32 right[2];
} Guard;

_Static_assert(sizeof(Block) == 32 && __builtin_offsetof(Block, fp) == 16, "fixture layout");
_Static_assert(__builtin_offsetof(Guard, data) == 8 && __builtin_offsetof(Guard, right) == 40, "guard layout");

#ifdef X86_32_NATIVE
extern void fixture_sse2_x86(const Block *, const Block *, Block *);
#define SSE fixture_sse2_x86
#else
extern void aot_v7_sse(const Block *, const Block *, Block *);
#define SSE aot_v7_sse
#endif

static void init(Guard *g, u32 seed) {
    g->left[0] = 0x12345678u; g->left[1] = 0xdeadbeefu;
    g->right[0] = 0xa55aa55au; g->right[1] = 0xfedcba98u;
    for (unsigned i = 0; i < 4; ++i) {
        seed = seed * 1664525u + 1013904223u;
        g->data.lanes[i] = seed;
    }
    for (unsigned i = 0; i < 2; ++i) {
        seed = seed * 1664525u + 1013904223u;
        g->data.fp[i] = (double)(seed & 65535u) / 8.0 - 4096.0;
    }
}

static int guard_ok(const Guard *g) {
    return g->left[0] == 0x12345678u && g->left[1] == 0xdeadbeefu &&
           g->right[0] == 0xa55aa55au && g->right[1] == 0xfedcba98u;
}
static int same_data(const Block *a, const Block *b) {
    for (unsigned i = 0; i < 4; ++i) if (a->lanes[i] != b->lanes[i]) return 0;
    for (unsigned i = 0; i < 2; ++i) if (a->fp[i] != b->fp[i]) return 0;
    return 1;
}

static void check(u32 aSeed, u32 bSeed, u32 *integer, u32 *fp, u32 *guard, u32 *digest) {
    Guard a, b, out, originalA, originalB;
    init(&a, aSeed); init(&b, bSeed); init(&out, 0);
    init(&originalA, aSeed); init(&originalB, bSeed);
    SSE(&a.data, &b.data, &out.data);
    int integerOK = 1, fpOK = 1;
    for (unsigned i = 0; i < 4; ++i) {
        unsigned j = (i + 1u) & 3u;
        u32 expected = (originalA.data.lanes[j] + originalB.data.lanes[j]) ^ originalB.data.lanes[i];
        u32 actual = out.data.lanes[i];
        if (actual != expected) integerOK = 0;
        *digest = (*digest ^ actual) * 16777619u;
    }
    for (unsigned i = 0; i < 2; ++i) {
        volatile double product = originalA.data.fp[i] * originalB.data.fp[i];
        double expected = product + originalB.data.fp[i];
        union { double d; u32 words[2]; } actual = { .d = out.data.fp[i] };
        union { double d; u32 words[2]; } oracle = { .d = expected };
        if (actual.words[0] != oracle.words[0] || actual.words[1] != oracle.words[1]) fpOK = 0;
        *digest = (*digest ^ actual.words[0]) * 16777619u;
        *digest = (*digest ^ actual.words[1]) * 16777619u;
    }
    *integer += integerOK;
    *fp += fpOK;
    *guard += guard_ok(&a) && guard_ok(&b) && guard_ok(&out) &&
              same_data(&a.data, &originalA.data) && same_data(&b.data, &originalB.data);
}
void v7_validate(u32 *integer, u32 *fp, u32 *guard, u32 *digest) {
    const u32 edges[] = {0, 1, 7, 8, 0xffffffffu, 0x80000000u, 0x7fffffffu};
    u32 state = 42u;
    *integer = *fp = *guard = 0;
    *digest = 2166136261u;
    for (unsigned i = 0; i < 7; ++i)
        for (unsigned j = 0; j < 7; ++j)
            check(edges[i], edges[j], integer, fp, guard, digest);
    for (unsigned i = 0; i < 10000; ++i) {
        state = state * 1664525u + 1013904223u;
        check(state, state * 22695477u + 1u, integer, fp, guard, digest);
    }
}
