"""Files layout contract and shell-only routing, with no game or key inputs."""
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "tools/ios-performance-kit"
HEADER = ROOT / "frontend-ios/Shell/App/CustomButtonFiles.h"
SPEC = importlib.util.spec_from_file_location("runtime_kit_custom", KIT / "install.py")
kit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kit)
PAD = ROOT / "engine/dm/ios/Sources/DmGamepad.m"
NAMES = {"A","B","X","Y","L3","R3","L","R","ZL","ZR","Plus","Minus",
         "Dpad_Left","Dpad_Up","Dpad_Right","Dpad_Down","L_Stick","R_Stick"}

class CustomButtons(unittest.TestCase):
    def test_template_and_runtime_enum_agree(self):
        entries = re.findall(r'\{"(\w+)",(\d+),(\d+),(\d+)\}', HEADER.read_text())
        self.assertEqual({e[0] for e in entries}, NAMES)
        self.assertEqual(len(entries),18)
        overlay = (KIT / "src/CustomTouchOverlay.inc").read_text()
        names = re.search(r'dm_files_names\[\] = \{(.*?)\};', overlay, re.S).group(1)
        self.assertEqual(re.findall(r'@"(\w+)"', names), [e[0] for e in entries])
        # At the documented reference safe area the defaults stay in bounds and clear of each other.
        for a,x,y,w in entries:
            x,y,w = map(float,(x,y,w))
            h = w*64/120 if a in ("Plus","Minus") else w
            self.assertTrue(w/2<=x<=780-w/2 and h/2<=y<=370-h/2, a)
            for b,xx,yy,ww in entries:
                if a>=b: continue
                xx,yy,ww = map(float,(xx,yy,ww))
                hh = ww*64/120 if b in ("Plus","Minus") else ww
                self.assertTrue(abs(x-xx)>=(w+ww)/2 or abs(y-yy)>=(h+hh)/2,(a,b))
    def test_bounded_load_and_safe_fallback(self):
        s=(KIT/"src/CustomTouchOverlay.inc").read_text()
        for marker in ("NSURLIsSymbolicLinkKey","4*1024*1024","64*1024","w<=1024 && h<=1024",
                       "CGImageSourceGetCount(src)==1","dm_files_number","_filesConfig=nil","[self reset]"):
            self.assertIn(marker,s)
        self.assertIn("owner.fillColor=has ? NULL",s)
        self.assertIn("owner.strokeColor=has ? NULL",s)
        self.assertIn("text.hidden=has",s)
        self.assertIn("NSDataWritingWithoutOverwriting",HEADER.read_text())
        self.assertIn("dm_custom_button_seed()", (ROOT/"frontend-ios/Shell/App/ShellMain.m").read_text())
    @unittest.skipUnless(sys.platform=="darwin", "Foundation requires macOS")
    def test_real_files_seed_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/"check"
            subprocess.run(["clang","-fobjc-arc","-framework","Foundation","-I",str(HEADER.parent),
                            str(KIT/"tests/custom_button_files_check.m"),"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)
    @unittest.skipUnless(PAD.is_file(), "sync engine first")
    def test_source_adapter_preserves_native_publisher_and_registers_reload(self):
        original=PAD.read_text()
        result=kit.patch_files_pad(kit.patch_pad(original))
        self.assertIn('#include "CustomTouchOverlay.inc"',result)
        self.assertIn("UIApplicationDidBecomeActiveNotification",result)
        self.assertIn("NX2AppleReloadCustomButtons",result)
        self.assertIn("C_BTN | (uint64_t)b << 8",result)
        self.assertIn("C_STICK | (uint64_t)i << 8",result)
        self.assertEqual(result.split("// ---- Physical controllers ----",1)[1],
                         original.split("// ---- Physical controllers ----",1)[1])
        with self.assertRaises(ValueError):
            kit.patch_files_pad(result)
    def test_shell_only_bypasses_secret_game_path(self):
        old=(ROOT/".github/workflows/build.yml").read_text()
        new=(ROOT/".github/workflows/build-ipa.yml").read_text()
        self.assertIn("uses: ./.github/workflows/build-ipa.yml",old)
        self.assertIn("if: inputs.build_mode == 'shell-only'",old)
        self.assertIn("if: inputs.build_mode == 'game'",old)
        self.assertNotIn("secrets: inherit",old)
        self.assertIn('if [[ "$BUILD_MODE" == shell-only || "$HAS_GAME" != true ]]; then',new)
        self.assertIn("workflow_call:",new)
        self.assertIn("if: steps.mode.outputs.game == 'false'",new)
        self.assertIn("if: steps.mode.outputs.game == 'true'",new)

if __name__=="__main__":
    unittest.main()
