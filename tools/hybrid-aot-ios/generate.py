"""Compile a fixed, original x86-like arithmetic program to Apple ARM64 assembly.

Only this small bounded synthetic IR is accepted. It does not load executable
files, map arbitrary memory, or translate real applications.
"""
from pathlib import Path
import sys
from fixture_translate import generate_v5
from fixture_v6 import generate_v6
from fixture_v7 import generate_v7

# The synthetic program has one 32-bit accumulator and eight scratch words.
PROGRAM = [
    ("add", 5), ("store", 0), ("xor", 0x13579BDF), ("call", "mix"),
    ("store", 1), ("load", 0), ("add_mem", 1), ("rotate_fallback", 7),
    ("xor", 0xA55AA55A),
]


def generate(program):
    out = [".text", ".p2align 2", ".globl _aot_eval", "_aot_eval:",
           "    stp x29, x30, [sp, #-16]!", "    mov x29, sp", "    sub sp, sp, #32"]
    initialized = set()
    for op, arg in program:
        if op in {"store", "load", "add_mem"}:
            if not isinstance(arg, int) or not 0 <= arg < 8:
                raise ValueError("scratch address outside the eight-word fixture")
            if op != "store" and arg not in initialized:
                raise ValueError("uninitialized scratch word")
            if op == "store":
                out.append(f"    str w0, [sp, #{arg * 4}]")
                initialized.add(arg)
            elif op == "load":
                out.append(f"    ldr w0, [sp, #{arg * 4}]")
            else:
                out.extend([f"    ldr w1, [sp, #{arg * 4}]", "    add w0, w0, w1"])
        elif op == "add" and isinstance(arg, int) and 0 <= arg < 4096:
            out.append(f"    add w0, w0, #{arg}")
        elif op == "xor" and isinstance(arg, int) and 0 <= arg <= 0xffffffff:
            out.extend([f"    movz w1, #{arg & 65535}",
                        f"    movk w1, #{arg >> 16}, lsl #16", "    eor w0, w0, w1"])
        elif op == "call" and arg == "mix":
            out.append("    bl Lmix")
        elif op == "rotate_fallback" and isinstance(arg, int) and 0 <= arg < 32:
            out.extend([f"    mov w1, #{arg}", "    bl _aot_fallback_rotate"])
        else:
            raise ValueError("unsupported synthetic instruction")
    out += ["    add sp, sp, #32", "    ldp x29, x30, [sp], #16", "    ret",
            ".p2align 2", "Lmix:", "    mov w1, #3", "    mul w0, w0, w1",
            "    add w0, w0, #17", "    ret"]
    return "\n".join(out) + "\n"


# V2 is a fixed, original fixture, not a general control-flow or PE loader.
# The loop count is derived from three input bits, hence 1..8 iterations.
def generate_v2():
    out = [
        ".text", ".p2align 2", ".globl _aot_v2_eval", "_aot_v2_eval:",
        "    stp x29, x30, [sp, #-16]!", "    mov x29, sp",
        "    stp x19, x20, [sp, #-16]!", "    stp x21, x22, [sp, #-16]!",
        "    sub sp, sp, #32", "    stp xzr, xzr, [sp]", "    stp xzr, xzr, [sp, #16]",
        "    mov w19, w0", "    and w20, w0, #7", "    add w20, w20, #1",
        "    mov w21, #0", "    movz w22, #65535", "    movk w22, #32767, lsl #16",
        "Lv2_loop:", "    str w19, [sp, x21, lsl #2]",
        "    adds w19, w19, w22", "    b.cc Lv2_no_carry",
        "    eor w19, w19, #1", "    b Lv2_parity",
        "Lv2_no_carry:", "    add w19, w19, w21",
        "Lv2_parity:", "    tbnz w19, #0, Lv2_odd",
        "    mov w0, w19", "    mov w1, #3", "    bl _aot_fallback_rotate",
        "    mov w19, w0", "    b Lv2_next",
        "Lv2_odd:", "    ldr w1, [sp, x21, lsl #2]", "    eor w19, w19, w1",
        "Lv2_next:", "    add w21, w21, #1", "    cmp w21, w20", "    b.lo Lv2_loop",
        "    sub w21, w20, #1", "    ldr w1, [sp, x21, lsl #2]", "    eor w0, w19, w1",
        "    add sp, sp, #32", "    ldp x21, x22, [sp], #16",
        "    ldp x19, x20, [sp], #16", "    ldp x29, x30, [sp], #16", "    ret",
    ]
    # Pack CF, ZF, SF, OF, AF, PF into bits 0..5. AArch64 subtraction's
    # carry means no borrow, so invert it for the x86 SUB carry flag.
    for name, instr, carry in [("add", "adds", "cs"), ("sub", "subs", "cc")]:
        out += [".p2align 2", f".globl _aot_flags_{name}", f"_aot_flags_{name}:",
                f"    {instr} w2, w0, w1", f"    cset w3, {carry}",
                "    cset w4, eq", "    orr w3, w3, w4, lsl #1",
                "    cset w4, mi", "    orr w3, w3, w4, lsl #2",
                "    cset w4, vs", "    orr w3, w3, w4, lsl #3",
                "    eor w4, w0, w1", "    eor w4, w4, w2",
                "    ubfx w4, w4, #4, #1", "    orr w3, w3, w4, lsl #4",
                "    and w4, w2, #255", "    eor w4, w4, w4, lsr #4",
                "    eor w4, w4, w4, lsr #2", "    eor w4, w4, w4, lsr #1",
                "    mvn w4, w4", "    and w4, w4, #1", "    orr w0, w3, w4, lsl #5", "    ret"]
    out += [".p2align 2", ".globl _aot_v2_float", "_aot_v2_float:",
            "    fmul d0, d0, d1", "    fadd d0, d0, d1", "    ret"]
    return "\n".join(out) + "\n"


def generate_v3():
    # Fixed four-lane SSE-like fixtures, lowered to NEON. Arrays are exactly
    # four words. The separate memory fixture accepts only indices 0..63.
    return "\n".join([
        ".text", ".p2align 2", ".globl _aot_v3_simd", "_aot_v3_simd:",
        "    ldr q0, [x0]", "    ldr q1, [x1]",
        "    add v2.4s, v0.4s, v1.4s", "    mul v2.4s, v2.4s, v1.4s",
        "    ext v2.16b, v2.16b, v2.16b, #4",
        "    eor v2.16b, v2.16b, v0.16b", "    str q2, [x2]", "    ret",
        ".p2align 2", ".globl _aot_v3_simd_float", "_aot_v3_simd_float:",
        "    ldr q0, [x0]", "    ldr q1, [x1]",
        "    fmul v2.4s, v0.4s, v1.4s", "    fadd v2.4s, v2.4s, v1.4s",
        "    str q2, [x2]", "    ret",
        ".p2align 2", ".globl _aot_v3_store", "_aot_v3_store:",
        "    cmp w1, #64", "    b.hs Lv3_reject",
        "    str w2, [x0, w1, uxtw #2]", "    mov w0, #1", "    ret",
        "Lv3_reject:", "    mov w0, #0", "    ret",
    ]) + "\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: generate.py output.S")
    Path(sys.argv[1]).write_text(generate(PROGRAM) + generate_v2() + generate_v3() + generate_v5() + generate_v6() + generate_v7())
