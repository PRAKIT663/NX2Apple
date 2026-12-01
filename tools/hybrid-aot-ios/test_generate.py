import unittest
from fixture_translate import FIXTURE, translate, generate_v5
from fixture_v6 import STACK, stack_translate, optimized, generate_v6
from fixture_v7 import SSE, translate_sse, generate_v7
from generate import PROGRAM, generate, generate_v2, generate_v3


class GeneratorTests(unittest.TestCase):
    def test_fixed_program(self):
        code = generate(PROGRAM)
        self.assertIn("bl Lmix", code)
        self.assertIn("bl _aot_fallback_rotate", code)
        self.assertIn("str w0, [sp, #0]", code)
        self.assertIn("ldr w1, [sp, #4]", code)
        self.assertIn("ldp x29, x30, [sp], #16", code)

    def test_v2_fixture(self):
        code = generate_v2()
        self.assertIn("and w20, w0, #7", code)
        self.assertIn("b.lo Lv2_loop", code)
        self.assertIn("cset w3, cs", code)
        self.assertIn("cset w3, cc", code)
        self.assertIn("fmul d0, d0, d1", code)
        self.assertIn("ldp x19, x20, [sp], #16", code)

    def test_v3_fixture(self):
        code = generate_v3()
        self.assertIn("mul v2.4s, v2.4s, v1.4s", code)
        self.assertIn("ext v2.16b, v2.16b, v2.16b, #4", code)
        self.assertIn("fmul v2.4s, v0.4s, v1.4s", code)
        self.assertLess(code.index("b.hs Lv3_reject"), code.index("str w2"))
        self.assertIn("cmp w1, #64", code)

    def test_v5_original_x86_bytes(self):
        code = generate_v5()
        self.assertIn("b.eq Lv5_1f", code)
        self.assertIn("b.ne Lv5_c", code)
        self.assertIn("ror w0, w0, #27", code)
        self.assertIn("subs w2, w2, #1", code)
        for changed in [FIXTURE[:-1], FIXTURE + b"\x90", bytes([0x90]) + FIXTURE[1:]]:
            with self.assertRaises(ValueError):
                translate(changed)

    def test_v6_fixed_optimization_and_stack(self):
        code = generate_v6()
        self.assertIn("madd w0, w0, w4, w1", code)
        self.assertIn("csel w0, w3, w5, eq", code)
        self.assertIn("bl Lv6_stack_2c", code)
        self.assertIn("stp x29, x30, [sp, #16]", code)
        self.assertIn("ldp x29, x30, [sp, #16]", code)
        for bad in [STACK[:-1], STACK + b"\x90"]:
            with self.assertRaises(ValueError):
                stack_translate(bad)
        with self.assertRaises(ValueError):
            optimized(FIXTURE[:-1])

    def test_v7_sse2_fixture(self):
        code = generate_v7()
        self.assertIn("ext v0.16b, v0.16b, v0.16b, #4", code)
        self.assertIn("fmul v2.2d, v2.2d, v3.2d", code)
        self.assertIn("fadd v2.2d, v2.2d, v3.2d", code)
        self.assertIn("str q2, [x2, #16]", code)
        for bad in [SSE[:-1], SSE + b"\x90"]:
            with self.assertRaises(ValueError):
                translate_sse(bad)

    def test_memory_guards(self):
        for program in [[("store", -1)], [("store", 8)], [("load", 0)], [("add_mem", 7)]]:
            with self.assertRaises(ValueError):
                generate(program)

    def test_calls_are_fixed(self):
        for program in [[("call", "unknown")], [("rotate_fallback", 99)], [("jump", 1)]]:
            with self.assertRaises(ValueError):
                generate(program)


if __name__ == "__main__":
    unittest.main()
