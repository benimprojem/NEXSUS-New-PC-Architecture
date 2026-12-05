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
            reads=accesses("RA", 0, 4),
            writes=accesses("RA", 8, 4),
        )
        result = allocator.allocate_cycle([four_four])
        self.assertEqual(result["accepted"], ["region-4r4w"])
        self.assertEqual(result["read_slots_granted"], 4)
        self.assertEqual(result["write_slots_granted"], 4)

        eight_two = RACRequest(
            "region-2r8w",
            reads=accesses("DA", 0, 2),
            writes=accesses("DA", 8, 8),
        )
        result = allocator.allocate_cycle([eight_two])
        self.assertEqual(result["accepted"], ["region-2r8w"])
        self.assertEqual(result["read_slots_granted"], 2)
        self.assertEqual(result["write_slots_granted"], 8)

    def test_no_fixed_per_class_quota_and_idle_capacity_is_borrowable(self):
        allocator = RACAllocator()
        requests = [
            RACRequest(
                "hot-RA",
                reads=accesses("RA", 0, 60),
                writes=accesses("RA", 64, 50),
                age=10,
            ),
            RACRequest(
                "active-FA",
                reads=accesses("FA", 0, 20),
                writes=accesses("FA", 64, 14),
                age=9,
            ),
        ]
        result = allocator.allocate_cycle(requests)
        self.assertEqual(set(result["accepted"]), {"hot-RA", "active-FA"})
        self.assertEqual(result["read_slots_granted"], 80)
        self.assertEqual(result["write_slots_granted"], 64)
        self.assertGreater(
            sum(1 for bank, _index, _slots in requests[0].reads if bank == "RA"),
            0,
        )

    def test_one_region_can_use_capacity_not_reserved_by_idle_regions(self):
        allocator = RACAllocator()
        hot = RACRequest(
            "hot-MA",
            reads=accesses("MA", 0, 70),
            writes=accesses("MA", 80, 60),
        )
        result = allocator.allocate_cycle([hot])
        self.assertEqual(result["accepted"], ["hot-MA"])
        self.assertEqual(result["read_slots_granted"], 70)
        self.assertEqual(result["write_slots_granted"], 60)

    def test_aggregate_limits_are_never_exceeded(self):
        allocator = RACAllocator(read_budget=80, write_budget=64)
        requests = [
            RACRequest("a", reads=accesses("RA", 0, 50), writes=accesses("RA", 100, 40)),
            RACRequest("b", reads=accesses("FA", 0, 40), writes=accesses("FA", 100, 30)),
        ]
        result = allocator.allocate_cycle(requests)
        self.assertLessEqual(result["read_slots_granted"], 80)
        self.assertLessEqual(result["write_slots_granted"], 64)
        self.assertEqual(result["read_slots_granted"], 50)
        self.assertEqual(result["write_slots_granted"], 40)


if __name__ == "__main__":
    unittest.main(verbosity=2)
