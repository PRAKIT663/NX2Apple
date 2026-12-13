import io
import json
import os
import plistlib
from unittest import TestCase, main, mock
from zipfile import ZipFile
from prepare import BUDGET, HEIGHTS, OUTPUT, defaults
from verify import verify


class TestIPA(TestCase):
    def fixture(self, drop=None):
        cap, low = defaults()
        rows = [{"env": k, "default": value, "options": [[v, v] for v in keys]}
                for k, value, keys in [(OUTPUT, cap, HEIGHTS), (BUDGET, low, ["0", "32"]), ("DM_FPS", "0", ["0", "30", "60"])] if k != drop]
        binary = ("SR4Activation saints-row-iv installationToken activationCode "
                  "dragon-ball-activation.fcprakit02443.workers.dev NXButtonFiles custom_buttons "
                  "layout.json nxPlaceControls DM_SR4_OUTPUT DM_NVN_UPLOAD_SRC_MB")
        target = io.BytesIO()
        app = "Payload/Game.app/"
        with ZipFile(target, "w") as z:
            z.writestr(app+"game", binary.replace(drop, "") if drop else binary)
            z.writestr(app+"Info.plist", plistlib.dumps(dict(CFBundleExecutable="game",
                       UIFileSharingEnabled=drop!="sharing", LSSupportsOpeningDocumentsInPlace=True)))
            z.writestr(app+"romfs.id", "test")
            z.writestr(app+"dm/launcher.json", json.dumps(dict(settings=rows)))
            if drop == "locked":
                z.writestr(app+"dm/env.txt", BUDGET+"=32")
        with ZipFile(target) as z:
            return verify(z)

    def test_choices(self):
        for cap in HEIGHTS:
            for low in ("true", "false"):
                with mock.patch.dict(os.environ, SR4_HEIGHT=cap, SR4_LOW=low):
                    self.assertEqual(self.fixture(), "test")
        with mock.patch.dict(os.environ, SR4_HEIGHT="360"), self.assertRaises(ValueError):
            defaults()

    def test_missing_features(self):
        for drop in ["SR4Activation", "saints-row-iv", "NXButtonFiles", "layout.json", "sharing", "locked", "DM_FPS", BUDGET, OUTPUT]:
            with self.subTest(drop=drop), self.assertRaises(ValueError):
                self.fixture(drop)


if __name__ == "__main__":
    main()
