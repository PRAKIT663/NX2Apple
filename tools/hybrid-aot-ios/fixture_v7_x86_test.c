// Freestanding ELF32 runner. Only writes the result and exits.
typedef __UINT32_TYPE__ u32;
void v7_validate(u32 *, u32 *, u32 *, u32 *);

static void print_hex(u32 value) {
    const char hex[] = "0123456789abcdef";
    char output[9];
    for (unsigned i=0; i<8; ++i) output[i]=hex[(value >> (28u-i*4u)) & 15u];
    output[8]='\n';
    asm volatile("int $0x80" : : "a"(4), "b"(1), "c"(output), "d"(9) : "memory");
}
__attribute__((noreturn, force_align_arg_pointer))
void _start(void) {
    u32 integer, fp, guard, digest;
    v7_validate(&integer, &fp, &guard, &digest);
    print_hex(integer); print_hex(fp); print_hex(guard); print_hex(digest);
    int status = !(integer == 10049 && fp == 10049 && guard == 10049);
    asm volatile("int $0x80" : : "a"(1), "b"(status) : "memory");
    __builtin_unreachable();
}
