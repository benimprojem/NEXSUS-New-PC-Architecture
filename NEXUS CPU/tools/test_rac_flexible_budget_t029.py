#!/usr/bin/env python3
"""NEX-T029: prove work-conserving, demand-shaped logical RAC allocation.

80R/64W is a per-cycle aggregate ceiling, not a fixed per-class quota.
Physical sub-bank port limits remain independent constraints.
"""
import unittest

from rac_allocator import RACAllocator, RACRequest


def accesses(bank, start, count, slots=1):
    return tuple((bank, start + i, slots) for i in range(count))


class FlexibleRACBudgetT029(unittest.TestCase):
    def test_4r4w_and_2r8w_request_shapes_are_both_admissible(self):
        allocator = RACAllocator()
        four_four = RACRequest(
            "region-4r4w",
            reads=(("RA_B0", 0, 1), ("RA_B0", 1, 1),
                   ("RA_B1", 0, 1), ("RA_B1", 1, 1)),
            writes=(("RA_B0", 8, 1), ("RA_B0", 9, 1),
                    ("RA_B1", 8, 1), ("RA_B1", 9, 1)),
        )
        result = allocator.allocate_cycle(
            [four_four],
            physical_read_ports={"RA_B0": 2, "RA_B1": 2},
            physical_write_ports={"RA_B0": 2, "RA_B1": 2},
        )
        self.assertEqual(result["accepted"], ["region-4r4w"])
        self.assertEqual(result["read_slots_granted"], 4)
        self.assertEqual(result["write_slots_granted"], 4)

        eight_two = RACRequest(
            "region-2r8w",
            reads=(("DA_B0", 0, 1), ("DA_B0", 1, 1)),
            writes=tuple((f"DA_B{i}", 8, 1) for i in range(8)),
        )
        result = allocator.allocate_cycle(
            [eight_two],
            physical_read_ports={"DA_B0": 4},
            physical_write_ports={f"DA_B{i}": 2 for i in range(8)},
        )
        self.assertEqual(result["accepted"], ["region-2r8w"])
        self.assertEqual(result["read_slots_granted"], 2)
        self.assertEqual(result["write_slots_granted"], 8)

    def test_no_fixed_per_class_quota_and_idle_capacity_is_borrowable(self):
        allocator = RACAllocator()
        hot_compute = RACRequest(
            "hot-compute-domain",
            reads=accesses("RA", 0, 30) + accesses("FA", 0, 30),
            writes=accesses("RA", 0, 20) + accesses("FA", 0, 20),
            age=10,
        )
        data_stage = RACRequest(
            "data-stage-domain",
            reads=accesses("DA", 0, 12) + accesses("MA", 0, 2, slots=4),
            writes=accesses("DA", 0, 8) + accesses("MA", 8, 4, slots=4),
            age=9,
        )
        result = allocator.allocate_cycle([hot_compute, data_stage])
        self.assertEqual(set(result["accepted"]), {
            "hot-compute-domain", "data-stage-domain"
        })
        self.assertEqual(result["read_slots_granted"], 80)
        self.assertEqual(result["write_slots_granted"], 64)
        self.assertEqual(result["physical_reads"], {
            "RA": 30, "FA": 30, "DA": 12, "MA": 2
        })
        self.assertEqual(result["physical_writes"], {
            "RA": 20, "FA": 20, "DA": 8, "MA": 4
        })

    def test_one_region_can_use_capacity_not_reserved_by_idle_regions(self):
        allocator = RACAllocator()
        # 17 MA reads × 4 slots + 2 DA reads = 70R; 15 MA writes × 4 = 60W.
        # Spread across the eight selected physical sub-banks so each stays
        # within MA 4R/2W and DA 4R/2W per-sub-bank limits.
        ma_reads = tuple(
            (f"MA_B{i % 8}", i // 8, 4) for i in range(17)
        )
        ma_writes = tuple(
            (f"MA_B{i % 8}", 8 + i // 8, 4) for i in range(15)
        )
        da_reads = (("DA_B0", 0, 1), ("DA_B1", 0, 1))
        hot = RACRequest("hot-data-vector-domain",
                         reads=ma_reads + da_reads, writes=ma_writes)
        physical_reads = {f"MA_B{i}": 4 for i in range(8)}
        physical_reads.update({"DA_B0": 4, "DA_B1": 4})
        physical_writes = {f"MA_B{i}": 2 for i in range(8)}
        result = allocator.allocate_cycle(
            [hot],
            physical_read_ports=physical_reads,
            physical_write_ports=physical_writes,
        )
        self.assertEqual(result["accepted"], ["hot-data-vector-domain"])
        self.assertEqual(result["read_slots_granted"], 70)
        self.assertEqual(result["write_slots_granted"], 60)

    def test_aggregate_limits_are_never_exceeded(self):
        allocator = RACAllocator(read_budget=80, write_budget=64)
        requests = [
            RACRequest(
                "a",
                reads=accesses("RA", 0, 25) + accesses("FA", 0, 25),
                writes=accesses("RA", 0, 20) + accesses("FA", 0, 20),
            ),
            RACRequest(
                "b",
                reads=accesses("DA", 0, 20) + accesses("MA", 0, 5, slots=4),
                writes=accesses("DA", 0, 10) + accesses("MA", 8, 5, slots=4),
            ),
        ]
        result = allocator.allocate_cycle(requests)
        self.assertLessEqual(result["read_slots_granted"], 80)
        self.assertLessEqual(result["write_slots_granted"], 64)
        self.assertEqual(result["read_slots_granted"], 50)
        self.assertEqual(result["write_slots_granted"], 40)


if __name__ == "__main__":
    unittest.main(verbosity=2)
