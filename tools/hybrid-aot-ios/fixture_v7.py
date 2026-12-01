"""Translate the exact original x86-32 SSE2 cdecl fixture at build time."""
from pathlib import Path

SSE = bytes.fromhex(
    "8b4424048b5424088b4c240cf30f6f00f30f6f0a660ffec1660f70c039"
    "660fefc1f30f7f01660f105010660f105a10660f59d3660f58d3660f115110c3"
)
# cdecl pointers from esp+4/8/12 map to AAPCS64 x0/x1/x2.
# Every access is within the declared 32-byte input/output objects.
OPS = {
    "8b442404": ["mov x0, x0"],
    "8b542408": ["mov x1, x1"],
    "8b4c240c": ["mov x2, x2"],
    "f30f6f00": ["ldr q0, [x0]"],
    "f30f6f0a": ["ldr q1, [x1]"],
    "660ffec1": ["add v0.4s, v0.4s, v1.4s"],
    "660f70c039": ["ext v0.16b, v0.16b, v0.16b, #4"],
    "660fefc1": ["eor v0.16b, v0.16b, v1.16b"],
    "f30f7f01": ["str q0, [x2]"],
    "660f105010": ["ldr q2, [x0, #16]"],
    "660f105a10": ["ldr q3, [x1, #16]"],
    "660f59d3": ["fmul v2.2d, v2.2d, v3.2d"],
    "660f58d3": ["fadd v2.2d, v2.2d, v3.2d"],
    "660f115110": ["str q2, [x2, #16]"],
    "c3": ["ret"],
}
OPS = {bytes.fromhex(k): v for k, v in OPS.items()}


def translate_sse(data):
    if data != SSE:
        raise ValueError("only the exact original 32-bit SSE2 fixture is accepted")
    out = [".text", ".p2align 2", ".globl _aot_v7_sse", "_aot_v7_sse:"]
    pos = 0
    while pos < len(data):
        for encoding, arm in OPS.items():
            if data.startswith(encoding, pos):
                out.extend("    " + instruction for instruction in arm)
                pos += len(encoding)
                break
        else:
            raise ValueError("unknown SSE2 fixture instruction")
    return "\n".join(out) + "\n"


def generate_v7():
    return translate_sse(bytes.fromhex(Path(__file__).with_name("fixture_sse2_x86.hex").read_text()))
