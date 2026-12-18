"""Exercise the independent word comparison without Docker or task downloads."""

import struct
import unittest
from importlib import import_module

elf = import_module("examples.harbor-terminus.audit_elf")


class ElfAuditTests(unittest.TestCase):
    def test_file_offset_virtual_address_and_zero_fill_are_distinct(self):
        binary = bytearray(512)
        binary[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<QQ", binary, 32, 64, 128)
        struct.pack_into("<5H", binary, 54, 56, 1, 64, 3, 1)
        base = 0x100400000
        struct.pack_into("<I4xQQ8xQQ", binary, 64, 1, 400, base, 9, 16)
        struct.pack_into("<Q", binary, 128 + 64 + 24, 350)
        binary[350:357] = b"\0.text\0"
        struct.pack_into("<I12xQQQ", binary, 128 + 128, 1, base + 4, 404, 5)
        struct.pack_into("<IIB", binary, 400, 17, 0xFEDCBA98, 37)
        reference, mapped = elf.regions(binary)
        self.assertEqual(reference, {str(base + 4): 0xFEDCBA98})
        self.assertEqual(
            mapped,
            {
                str(base): 17,
                str(base + 4): 0xFEDCBA98,
                str(base + 8): 37,
                str(base + 12): 0,
            },
        )

    def test_errors_outside_the_reference_are_visible_separately(self):
        ref = {"4": 1, "8": 2, "12": 3}
        result = elf.compare(
            {"0": 0, "4": 1, "8": 3, "16": 4, "20": 5},
            ref,
            ref | {"0": 1179403647, "16": 4},
        )
        self.assertEqual(
            result,
            dict(
                reference=3,
                matched=1,
                wrong=1,
                wrong_signed_only=0,
                missing=1,
                extra_correct=1,
                extra_wrong=1,
                extra_wrong_signed_only=0,
                outside=1,
                mapped=5,
            ),
        )
        for value in (True, "1", 1.0):
            with self.assertRaises(ValueError):
                elf.compare({"4": value}, ref, ref)

    def test_signed_words_remain_wrong_under_the_unsigned_reference(self):
        result = elf.compare(
            {"4": -1, "8": -(2**31), "12": -2},
            {"4": 0xFFFFFFFF},
            {"4": 0xFFFFFFFF, "8": 0x80000000, "12": 1},
        )
        self.assertEqual((result["wrong"], result["wrong_signed_only"]), (1, 1))
        self.assertEqual(
            (result["extra_wrong"], result["extra_wrong_signed_only"]), (2, 1)
        )
