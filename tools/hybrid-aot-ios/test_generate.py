import unittest
from generate import PROGRAM, generate, generate_v2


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
