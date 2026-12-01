"""Validate safe sampler policy and actual idle-cache controls without game data."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(sys.argv.pop(1)).resolve()
SOURCE = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()


def function(kind, name):
    start = SOURCE.index("static " + kind + " " + name + "(")
    return SOURCE[start:SOURCE.index("\n}\n", start) + 3]


class TextureControls(unittest.TestCase):
    def test_lod_and_idle_policy(self):
        functions = (
            ("float", "texture_lod_choice"), ("int", "texture_surface_eligible"), ("float", "texture_lod_bias"),
            ("unsigned", "texture_aniso_cap"), ("float", "texture_limit_aniso"),
            ("unsigned", "texture_idle_ds"), ("int", "texture_sweep_policy"),
        )
        code = "#include <assert.h>\n#include <string.h>\n#include <math.h>\nenum { PKG_IDLE_DS = 300 };\n"
        code += "".join(function(*f) for f in functions)
        code += r'''
int main(void) {
    assert(texture_lod_choice(0)==0 && texture_lod_choice("2")==0);
    assert(texture_lod_choice("0.5")==0.5f && texture_lod_choice("1")==1);
    assert(texture_lod_bias(0,0.5f,5,1,0,0,1,1,0,5)==0.5f);
    assert(texture_lod_bias(0,1,5,1,0,0,6,1,0,5)==1);
    assert(texture_lod_bias(0,0,5,1,0,0,1,1,0,5)==0);
    assert(texture_lod_bias(-1,1,5,1,0,0,1,1,0,5)==-1);
    assert(texture_lod_bias(0,1,5,1,1,0,1,1,0,5)==0);
    assert(texture_lod_bias(0,1,5,1,0,1,1,1,0,5)==0);
    assert(texture_lod_bias(0,1,1,1,0,0,1,1,0,5)==0);
    assert(texture_lod_bias(0,1,5,1,0,0,0,1,0,5)==0);
    assert(texture_lod_bias(0,1,5,1,0,0,1,1,1,5)==0);
    assert(texture_lod_bias(0,1,5,1,0,0,1,1,0,1)==0);
    assert(texture_lod_bias(0,1,5,1,0,0,1,1,NAN,5)==0);
    assert(texture_aniso_cap("0")==0 && texture_aniso_cap("4")==4);
    assert(texture_aniso_cap("99")==0);
    assert(texture_limit_aniso(16,4,1)==4);
    assert(texture_limit_aniso(16,4,0)==16 && texture_limit_aniso(2,4,1)==2);
    assert(texture_limit_aniso(16,0,1)==16);
    assert(texture_idle_ds("15")==150);
    assert(texture_idle_ds("30")==300 && texture_idle_ds(0)==300);
    assert(texture_idle_ds("60")==600 && texture_idle_ds("1")==300);
    assert(texture_sweep_policy("auto",1)==1 && texture_sweep_policy("auto",0)==0);
    assert(texture_sweep_policy("0",1)==0 && texture_sweep_policy("1",0)==1);
}
'''
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "test.c"
            exe = Path(d) / "test"
            src.write_text(code)
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Werror", str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_eviction_safety_retained(self):
        start = SOURCE.index("static uint64_t pkg_evict_idle(unsigned *n_out) {")
        end = SOURCE.index("static uint64_t pool_walk(", start)
        evict = SOURCE[start:end]
        for condition in ("pk->sparse", "pk->ps", "pk->view", "pk->tex.heap", "pk->stored", "pk->movie_gen",
                          "gws_owned", "tex_object_pinned", "own_shared_locked", "entry_holds"):
            self.assertIn(condition, evict)
        self.assertIn("now - last_use < idle_ds", evict)
        self.assertIn('getenv("DM_NVN_TEX_LOD_BIAS")', SOURCE)
        self.assertIn('d.lodBias = texture_lod_bias(d.lodBias,', SOURCE)
        self.assertIn('getenv("DM_NVN_ANISO_MAX")', SOURCE)
        self.assertIn('texture_sweep_policy(e, small_working_set', evict)


if __name__ == "__main__":
    unittest.main()
