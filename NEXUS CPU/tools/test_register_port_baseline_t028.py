"""NEX-T028: selected register-port baseline contract and workload validation."""
import unittest

from register_port_baseline_t028 import (
    BANKS_PER_CLASS, CLASSES, SELECTED_PORTS, run_validation,
)


class RegisterPortBaselineT028(unittest.TestCase):
    def test_selected_per_bank_port_map_is_exact(self):
        self.assertEqual(SELECTED_PORTS, {
            "RA": {"read": 2, "write": 2},
            "FA": {"read": 2, "write": 2},
            "DA": {"read": 4, "write": 2},
            "MA": {"read": 4, "write": 2},
        })
        self.assertEqual(BANKS_PER_CLASS, 8)
        self.assertEqual(CLASSES, ("RA", "FA", "DA", "MA"))

    def test_da_tracks_class_maximum_and_global_rac_is_unchanged(self):
        max_reads = max(v["read"] for v in SELECTED_PORTS.values())
        max_writes = max(v["write"] for v in SELECTED_PORTS.values())
        self.assertEqual(SELECTED_PORTS["DA"]["read"], max_reads)
        self.assertEqual(SELECTED_PORTS["DA"]["write"], max_writes)

    def test_all_dependency_workloads_complete_under_selected_baseline(self):
        data = run_validation(scale=1)
        self.assertTrue(data["architecture_baseline_selected"])
        self.assertFalse(data["physical_silicon_validated"])
        self.assertEqual(data["test_id"], "NEX-T028")
        self.assertEqual(data["bank_count_per_class"], 8)
        self.assertEqual(data["logical_rac_budget_per_core"], {
            "reads": 80, "writes": 64, "slot_bits": 64
        })
        self.assertEqual(data["workload_count"], 13)
        self.assertEqual(data["result_count"], 13)
        for row in data["results"]:
            self.assertEqual(row["status"], "completed", row["workload"])
            self.assertTrue(row["completed"], row["workload"])
            self.assertEqual(row["retired_ops"], row["logical_ops"])
            self.assertGreater(row["cycles"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
