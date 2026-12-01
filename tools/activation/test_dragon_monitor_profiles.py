"""Synthetic tests for performance telemetry, thermal policy and local profiles."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(sys.argv.pop(1)).resolve()
FRONT = (ENGINE / "dm/ios/Sources/front_ios.m").read_text()
RENDERER = (ENGINE / "dm/gfx/nvn/nvn_mtl.m").read_text()
LAUNCHER = (ENGINE / "dm/ios/Sources/Launcher.swift").read_text()


def extract(src, marker):
    start = src.index(marker)
    return src[start:src.index("\n}\n", start) + 3]


class MonitorProfiles(unittest.TestCase):
    def test_thermal_hysteresis_and_gpu_sample(self):
        code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdatomic.h>
static _Atomic uint64_t g_cur_frame;
static uint64_t ready;
static double mtl_gpu_ms(uint64_t f) { return f==ready ? 12.5 : -1.0; }
''' + extract(FRONT, "static int thermal_output_cap(") + extract(RENDERER, "double mtl_latest_gpu_ms(") + r'''
int main(void) {
    assert(thermal_output_cap(0,2,1,0)==720);
    assert(thermal_output_cap(720,3,1,0)==540);
    assert(thermal_output_cap(540,2,1,0)==540);
    assert(thermal_output_cap(540,1,1,0)==540);
    assert(thermal_output_cap(540,1,1,1)==0);
    assert(thermal_output_cap(540,3,0,0)==0);
    assert(mtl_latest_gpu_ms()==-1);
    atomic_store(&g_cur_frame,100);
    ready=99; assert(mtl_latest_gpu_ms()==12.5);
    ready=92; assert(mtl_latest_gpu_ms()==12.5);
    ready=91; assert(mtl_latest_gpu_ms()==-1);
    atomic_store(&g_cur_frame,1); ready=0; assert(mtl_latest_gpu_ms()==12.5);
}
'''
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "policy.c"
            p.write_text(code)
            exe = Path(d) / "policy"
            subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Werror", str(p), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_telemetry_is_readonly_and_no_fake_scale(self):
        self.assertIn("atomic_load_explicit(&g_cur_frame", extract(RENDERER, "double mtl_latest_gpu_ms("))
        self.assertIn("mtl_gpu_ms(--f)", RENDERER)
        self.assertIn("TASK_VM_INFO_REV1_COUNT", FRONT)
        self.assertIn("os_proc_available_memory()", FRONT)
        self.assertIn("generation == g_thermal_generation", FRONT)
        self.assertIn("30 * NSEC_PER_SEC", FRONT)
        self.assertIn("MIN(scale, g_thermal_cap / shortSide)", FRONT)
        self.assertIn("1000.0 / fps", FRONT)
        self.assertIn("!m.fixed.contains(key)", LAUNCHER)
        self.assertIn("?.accepts(value) ?? false", LAUNCHER)

    @unittest.skipUnless(sys.platform == "darwin", "Xcode SDK only")
    def test_ios_memory_api_typecheck(self):
        code = r'''
#include <stdint.h>
#include <mach/mach.h>
#include <os/proc.h>
''' + extract(FRONT, "static uint64_t perf_footprint_mb(") + r'''
size_t headroom(void) { return os_proc_available_memory(); }
'''
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "memory.m"
            p.write_text(code)
            sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
            subprocess.run(["xcrun", "--sdk", "iphoneos", "clang", "-target", "arm64-apple-ios26.0",
                            "-isysroot", sdk, "-fobjc-arc", "-fsyntax-only", "-Werror=implicit-function-declaration", str(p)], check=True)

    @unittest.skipUnless(sys.platform == "darwin", "Swift compiler on Xcode runner")
    def test_graphics_profile_validated_and_local(self):
        code = "import Foundation\n" + extract(LAUNCHER, "private enum GraphicsProfileStore {") + r'''
let valid: (String, String) -> Bool = { key, value in
    if key == "DM_FPS_TARGET" { return ["30","60"].contains(value) }
    return key == "DM_SHOW_PERF" && ["0","1"].contains(value)
}
let captured = GraphicsProfileStore.capture(["DM_FPS_TARGET":"60","DM_SHOW_PERF":"1","ACCOUNT":"not saved"], valid: valid)
precondition(captured.count == 2 && captured["ACCOUNT"] == nil)
let restored = GraphicsProfileStore.restore(["DM_FPS_TARGET":"999","DM_SHOW_PERF":"1","DM_OUTPUT_SCALE":"1080"],
    current:["DM_FPS_TARGET":"30","DM_OUTPUT_SCALE":"720"], valid:valid)
precondition(restored["DM_FPS_TARGET"] == "30" && restored["DM_OUTPUT_SCALE"] == "720" && restored["DM_SHOW_PERF"] == "1")
let name = "profile-test-" + UUID().uuidString
let defaults = UserDefaults(suiteName:name)!
GraphicsProfileStore.write(["1": captured, "2": ["DM_FPS_TARGET":"30"]], defaults)
precondition(GraphicsProfileStore.read(defaults)["1"] == captured)
precondition(GraphicsProfileStore.read(defaults)["2"]?["DM_FPS_TARGET"] == "30")
defaults.removePersistentDomain(forName:name)
'''
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "profile.swift"
            exe = Path(d) / "profile"
            p.write_text(code)
            subprocess.run(["xcrun", "--sdk", "macosx", "swiftc", str(p), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
