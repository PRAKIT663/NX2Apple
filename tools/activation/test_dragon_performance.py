"""Synthetic policy tests. No proprietary game content is needed."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from apply_dragon_performance import update_settings

ENGINE = Path(sys.argv.pop(1)).resolve()


def extract(path, name):
    src = path.read_text()
    start = src.index("static int " + name + "(")
    return src[start:src.index("\n}\n", start) + 3]


class PerformanceTests(unittest.TestCase):
    def test_worker_and_hold_limits(self):
        renderer = ENGINE / "dm/gfx/nvn"
        src = "#include <assert.h>\n" + extract(renderer / "nvn_mtl.m", "fallback_prepare_workers") + extract(renderer / "hle_nvn.c", "fstep_limit_hold") + r'''
int main(void) {
    assert(fallback_prepare_workers(0,6)==2);
    assert(fallback_prepare_workers(0,1)==1);
    assert(fallback_prepare_workers(1,6)==1);
    assert(fallback_prepare_workers(4,6)==4);
    assert(fallback_prepare_workers(99,6)==4);
    assert(fstep_limit_hold(1,1,3,2)==2);
    assert(fstep_limit_hold(2,2,6,2)==4);
    assert(fstep_limit_hold(1,1,3,0)==3);
    assert(fstep_limit_hold(3,1,3,2)==3);
    assert(fstep_limit_hold(2,1,2,2)==2);
    assert(fstep_limit_hold(1,1,1,2)==1);
}
'''
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "policy.c"
            exe = Path(d) / "policy"
            c.write_text(src)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Werror", str(c), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_settings_preserve_capability_gate_and_choices(self):
        settings = ENGINE / "dm/games/settings.tsv"
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d)/"settings.tsv"
            copy.write_bytes(settings.read_bytes())
            update_settings(copy)
            initial = copy.read_bytes()
            update_settings(copy)
            self.assertEqual(copy.read_bytes(), initial)
            for line in copy.read_text().splitlines():
                if line.startswith(("DM_PSO_MTL4\t", "DM_FPS_HOLD\t")):
                    self.assertFalse(line.endswith("\t"))
            rows = {}
            for line in copy.read_text().splitlines():
                if line.strip() and not line.startswith("#"):
                    fields = line.split("\t")
                    self.assertNotIn(fields[0], rows)
                    rows[fields[0]] = fields
            self.assertEqual(rows["DM_PSO_PREPARE"][3], "1")
            self.assertEqual(rows["DM_PSO_PREPARE_THREADS"][3], "0")
            self.assertEqual(rows["DM_PSO_MTL4"][3], "0")
            self.assertEqual(rows["DM_PSO_PREBUILD"][3], "0")
            self.assertEqual(rows["DM_FPS_HOLD_LIMIT"][3], "2")
            self.assertEqual(rows["DM_FPS_HOLD_LIMIT"][8], "needs=DM_FPS_HOLD=on")
            self.assertIn("fixups:RENDER_SCALE", rows["DM_RENDER_SCALE"][4])

    def test_preset_preserves_shader_and_console_choices(self):
        source = (ENGINE / "dm/ios/Sources/Launcher.swift").read_text()
        start = source.index("private func applyGraphicsPreset")
        end = source.index("@ViewBuilder var playButton", start)
        preset = source[start:end]
        self.assertNotIn('"DM_PSO_MTL4"', preset)
        self.assertNotIn('"DM_OPMODE"', preset)
        self.assertNotIn('"DM_RENDER_SCALE"', preset)
        self.assertIn('m.values["DM_RENDER_SCALE"] == nil', source)
        self.assertIn("ภาพขาออกเท่านั้น", source)
        renderer = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()
        self.assertIn("if (no_bc()) {\n        n = fallback_prepare_workers", renderer)
        pacing = (ENGINE / "dm/gfx/nvn/hle_nvn.c").read_text()
        self.assertIn('getenv("DM_FPS_HOLD_LIMIT")', pacing)


if __name__ == "__main__":
    unittest.main()
