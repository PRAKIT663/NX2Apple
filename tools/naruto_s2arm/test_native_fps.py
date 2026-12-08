import unittest
from unittest.mock import Mock

from .native_fps import BUILD_ID, PATCH_ID, cadence_units, matched_writes, reviewed_build, verify_table


class NativeCadenceTests(unittest.TestCase):
    def test_display_setup_and_rate_change_together(self):
        image = Mock()
        image.locate.side_effect = [0, 0x400]
        image.image = bytearray(0x500)
        image.image[0x118:0x11c] = bytes.fromhex("2809c81a")
        image.image[0x428:0x42c] = bytes.fromhex("2409c81a")
        expected = [(0x118, bytes.fromhex("28008052")), (0x428, bytes.fromhex("24008052"))]
        self.assertEqual(matched_writes(image), expected)
        image.locate.side_effect = [0, 0x400]
        image.image[0x428] ^= 1
        with self.assertRaises(ValueError):
            matched_writes(image)

    def test_build_id_uses_reference_prefix_and_valid_byte_suffix(self):
        for suffix in ["", "12ab34cd", "ff" * 16]:
            self.assertTrue(reviewed_build((BUILD_ID + suffix).upper()))
        for invalid in [BUILD_ID[:-2], BUILD_ID + "1", BUILD_ID + "gz", BUILD_ID + "00" * 17]:
            self.assertFalse(reviewed_build(invalid))

    def test_other_builds_do_not_read_game_code(self):
        read_segments = Mock()
        for title, build in [("other", BUILD_ID), ("01006CF00CF60000", "other")]:
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                cadence_units([], ".", read_segments, lambda _: title, lambda _: build)
        read_segments.assert_not_called()

    def test_export_requires_only_the_switchable_guest_patch(self):
        fields = [PATCH_ID, "main", "2", "fps", "Storm 4", "", "naruto/display", "", "0", "60"]
        row = "\t".join(fields)
        verify_table(row)
        for invalid in ["", row + "\n" + row, row.replace(PATCH_ID, "fps:older"),
                        row.replace("\t2\t", "\t-\t"), row.replace("\t0\t60", "\t1\t60")]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                verify_table(invalid)
