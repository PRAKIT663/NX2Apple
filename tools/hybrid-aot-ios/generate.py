"""Compile a fixed, original x86-like arithmetic program to Apple ARM64 assembly.

Only this small bounded synthetic IR is accepted. It does not load executable
files, map arbitrary memory, or translate real applications.
"""
from pathlib import Path
import sys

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


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: generate.py output.S")
    Path(sys.argv[1]).write_text(generate(PROGRAM))
