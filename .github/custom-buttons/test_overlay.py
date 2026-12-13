"""Run in either the NX2Apple shell checkout or a clean game builder checkout."""
from pathlib import Path
import plistlib
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from check_shell import check
from install import HERE, install, install_pad


class OverlayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_geometry(self):
        exe = self.root / "geometry"
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        HERE / "test_geometry.c", "-lm", "-o", exe], check=True)
        subprocess.run([exe], check=True)

    def test_installer(self):
        shell = not Path("dm/ios/Sources/DmGamepad.m").exists()
        source = Path("frontend-ios/Shell/App" if shell else "dm/ios/Sources")
        main = source / ("ShellMain.m" if shell else "main.m")
        project = source.parent / ("project-shell.yml" if shell else "project.yml")
        pad = source / "DmGamepad.m"
        (self.root / source).mkdir(parents=True)
        for path in [project, main] + ([] if shell else [pad]):
            shutil.copyfile(path, self.root / path)
        install(self.root, shell)
        startup = (self.root / main).read_text()
        self.assertEqual(startup.count("nxPrepareButtonFiles();"), 1)
        if shell:
            self.assertIn("nxInstallPreview(g_library_vc)", startup)
            self.assertTrue((self.root / source / "NXPreview.h").exists())
        else:
            body = (self.root / pad).read_text()
            for mark in ("nxBegin:t", "nxPlaceControls]", "nxRefresh:all", "nxReload:nil"):
                self.assertEqual(body.count(mark), 1)
            with self.assertRaises(ValueError):
                install_pad(pad.read_text().replace("B_A = 0", "B_A = 1"))
        with self.assertRaises(ValueError):
            install(self.root, shell)

    def test_empty_shell_only(self):
        def archive(extra=None, sharing=True, preview=True):
            info = dict(UIFileSharingEnabled=sharing, LSSupportsOpeningDocumentsInPlace=True)
            with ZipFile(self.root / "Demo-shell-only-unsigned.ipa", "w") as z:
                prefix = "Payload/DmShell.app/"
                z.writestr(prefix + "Info.plist", plistlib.dumps(info))
                z.writestr(prefix + "DmShell", b"NXButtonPreview" if preview else b"")
                if extra:
                    z.writestr(prefix + extra, b"")
            check(self.root)
        archive()
        for extra in ("romfs.img", "a.NSP", "Frameworks/DmGame123.framework/Core", "romfs/file"):
            with self.assertRaises(ValueError):
                archive(extra)
        with self.assertRaises(ValueError):
            archive(sharing=False)
        with self.assertRaises(ValueError):
            archive(preview=False)


if __name__ == "__main__":
    unittest.main()
