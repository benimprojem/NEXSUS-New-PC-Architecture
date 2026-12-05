"""NEX-T024: fixed 16+16 logical register-group access contract."""
import unittest

from register_bank_model import RegisterAccessError, RegisterFile


class LogicalRegisterGroupsT024(unittest.TestCase):
    def test_group_boundaries_for_every_register_class(self):
        for bank in ("RA", "FA", "DA", "MA"):
            self.assertEqual(RegisterFile.logical_group(0), 0)
            self.assertEqual(RegisterFile.logical_group(15), 0)
            self.assertEqual(RegisterFile.logical_group(16), 1)
            self.assertEqual(RegisterFile.logical_group(31), 1)

    def test_cross_group_read_write_both_directions(self):
        for read_index, write_index in ((3, 20), (20, 3)):
            rf = RegisterFile()
            rf.write("RA", read_index, 0x55)
            self.assertEqual(
                rf.access_cycle_grouped([("RA", read_index)],
                                         [("RA", write_index, 0xAA)]),
                [0x55],
            )
            self.assertEqual(rf.read("RA", write_index), 0xAA)

    def test_distinct_dual_write_across_groups(self):
        rf = RegisterFile()
        rf.access_cycle_grouped([], [("RA", 2, 11), ("RA", 29, 22)])
        self.assertEqual((rf.read("RA", 2), rf.read("RA", 29)), (11, 22))

    def test_independent_reads_across_groups(self):
        rf = RegisterFile()
        rf.write("FA", 1, 101)
        rf.write("FA", 17, 117)
        self.assertEqual(rf.access_cycle_grouped([("FA", 1), ("FA", 17)], []),
                         [101, 117])

    def test_same_destination_multiwrite_is_rejected_atomically(self):
        rf = RegisterFile()
        with self.assertRaisesRegex(RegisterAccessError, "same-destination"):
            rf.access_cycle_grouped([], [("RA", 4, 1), ("RA", 4, 2)])
        self.assertEqual(rf.read("RA", 4), 0)

    def test_more_than_one_access_inside_one_group_is_not_assumed(self):
        rf = RegisterFile()
        with self.assertRaisesRegex(RegisterAccessError, "G0 read-path conflict"):
            rf.access_cycle_grouped([("RA", 0), ("RA", 15)], [])

    def test_all_register_classes_use_same_group_split(self):
        rf = RegisterFile()
        for bank, width in (("RA", 64), ("FA", 64), ("DA", 64), ("MA", 256)):
            value0, value1 = 1, (1 << (width - 1)) | 7
            rf.access_cycle_grouped([], [(bank, 0, value0), (bank, 31, value1)])
            self.assertEqual(rf.read(bank, 0), value0)
            self.assertEqual(rf.read(bank, 31), value1)


if __name__ == "__main__":
    unittest.main()
