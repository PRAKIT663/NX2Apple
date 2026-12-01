"""Build-time translation of the single original x86-64 fixture.

Only the checked-in, exact 42-byte program is accepted. There is no executable
loader, arbitrary bytecode execution, general memory mapping or runtime JIT.
The short relative branches are resolved from the actual instruction bytes.
"""
from pathlib import Path

FIXTURE = bytes.fromhex(
    "89f889f183e10783c10189f26bc00d01d0c1c005a901000000"
    "740431d0eb0201c883c20383e90175e3c3"
)
# Fixed instruction encodings from the original assembler output.
OPS = {
    "89f8": ["mov w0, w0"],      # eax <- edi (input/return share w0)
    "89f1": ["mov w2, w1"],      # ecx <- esi
    "83e107": ["and w2, w2, #7"],
    "83c101": ["add w2, w2, #1"],
    "89f2": ["mov w3, w1"],      # edx <- esi
    "6bc00d": ["mov w4, #13", "mul w0, w0, w4"],
    "01d0": ["add w0, w0, w3"],
    "c1c005": ["ror w0, w0, #27"],
    "a901000000": ["tst w0, #1"],
    "31d0": ["eor w0, w0, w3"],
    "01c8": ["add w0, w0, w2"],
    "83c203": ["add w3, w3, #3"],
    "83e901": ["subs w2, w2, #1"],
    "c3": ["ret"],
}
OPS = {bytes.fromhex(k): v for k, v in OPS.items()}
BRANCHES = {0x74: "b.eq", 0x75: "b.ne", 0xeb: "b"}


def translate(data):
    if data != FIXTURE:
        raise ValueError("only the original fixed fixture is accepted")
    decoded = {}
    targets = []
    pos = 0
    while pos < len(data):
        origin = pos
        if data[pos] in BRANCHES:
            delta = int.from_bytes(data[pos + 1:pos + 2], "little", signed=True)
            pos += 2
            target = pos + delta
            targets.append(target)
            decoded[origin] = [f"{BRANCHES[data[origin]]} Lv5_{target:x}"]
            continue
        for encoding, arm in OPS.items():
            if data.startswith(encoding, pos):
                decoded[origin] = arm
                pos += len(encoding)
                break
        else:
            raise ValueError("unknown fixture instruction")
    if not set(targets).issubset(decoded):
        raise ValueError("branch must land on an instruction")
    out = [".text", ".p2align 2", ".globl _aot_v5_fixture", "_aot_v5_fixture:"]
    for address, instructions in decoded.items():
        out.append(f"Lv5_{address:x}:")
        out.extend("    " + i for i in instructions)
    return "\n".join(out) + "\n"


def generate_v5():
    return translate(bytes.fromhex(Path(__file__).with_name("fixture_x86.hex").read_text()))
