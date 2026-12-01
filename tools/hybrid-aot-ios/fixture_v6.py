"""Two fixture-specific AOT exercises: branchless V5 and fixed stack/call."""
from pathlib import Path
from fixture_translate import FIXTURE

STACK = bytes.fromhex(
    "4883ec18893c248974240489f831f0894424088b7c24088b742404"
    "e80c000000030424334424044883c418c389f86bc00901f0c1c007c3"
)
STACK_OPS = {
    "4883ec18": ["sub sp, sp, #32", "stp x29, x30, [sp, #16]", "add x29, sp, #16"],
    "893c24": ["str w0, [sp]"],
    "89742404": ["str w1, [sp, #4]"],
    "89f8": ["mov w0, w0"],
    "31f0": ["eor w0, w0, w1"],
    "89442408": ["str w0, [sp, #8]"],
    "8b7c2408": ["ldr w0, [sp, #8]"],
    "8b742404": ["ldr w1, [sp, #4]"],
    "030424": ["ldr w2, [sp]", "add w0, w0, w2"],
    "33442404": ["ldr w2, [sp, #4]", "eor w0, w0, w2"],
    "4883c418": ["ldp x29, x30, [sp, #16]", "add sp, sp, #32"],
    "6bc009": ["add w0, w0, w0, lsl #3"],
    "01f0": ["add w0, w0, w1"],
    "c1c007": ["ror w0, w0, #25"],
    "c3": ["ret"],
}
STACK_OPS = {bytes.fromhex(k): v for k, v in STACK_OPS.items()}


def optimized(data):
    if data != FIXTURE:
        raise ValueError("optimization is proven only for the original V5 fixture")
    # Loop-invariant constant, fused integer multiply-add, and conditional
    # select replace the two-way branch. Original flags are dead except Z.
    return "\n".join([
        ".text", ".p2align 2", ".globl _aot_v6_optimized", "_aot_v6_optimized:",
        "    and w2, w1, #7", "    add w2, w2, #1", "    mov w4, #13",
        "Lv6_opt_loop:", "    madd w0, w0, w4, w1", "    ror w0, w0, #27",
        "    tst w0, #1", "    add w3, w0, w2", "    eor w5, w0, w1",
        "    csel w0, w3, w5, eq", "    add w1, w1, #3",
        "    subs w2, w2, #1", "    b.ne Lv6_opt_loop", "    ret",
    ]) + "\n"


def stack_translate(data):
    if data != STACK:
        raise ValueError("only the exact original 55-byte stack fixture is accepted")
    decoded, targets = {}, []
    pos = 0
    while pos < len(data):
        start = pos
        if data[pos] == 0xe8:
            delta = int.from_bytes(data[pos+1:pos+5], "little", signed=True)
            pos += 5
            target = pos + delta
            targets.append(target)
            decoded[start] = [f"bl Lv6_stack_{target:x}"]
            continue
        for encoding, arm in STACK_OPS.items():
            if data.startswith(encoding, pos):
                decoded[start] = arm
                pos += len(encoding)
                break
        else:
            raise ValueError("unknown stack fixture instruction")
    if not set(targets).issubset(decoded):
        raise ValueError("call target is not an instruction")
    out = [".text", ".p2align 2", ".globl _aot_v6_stack", "_aot_v6_stack:"]
    for address, instructions in decoded.items():
        out.append(f"Lv6_stack_{address:x}:")
        out.extend("    " + i for i in instructions)
    return "\n".join(out) + "\n"


def generate_v6():
    root = Path(__file__).parent
    return optimized(bytes.fromhex((root / "fixture_x86.hex").read_text())) + stack_translate(
        bytes.fromhex((root / "fixture_stack_x86.hex").read_text()))
