"""NEX-T026: class-specific physical RAC port sensitivity tests."""
import unittest

from register_class_port_sweep_t026 import (
    CLASSES, BANKS_PER_CLASS, candidate_profiles, run_sweep,
)


class RegisterClassPortSweepT026(unittest.TestCase):
    def test_candidates_vary_one_register_class_at_a_time(self):
        configs = candidate_profiles()
        self.assertEqual(len(configs), 13)
        self.assertEqual(configs[0]["name"], "uniform_reference_2R2W")
        for config in configs[1:]:
            self.assertIn(config["varied_class"], CLASSES)
            for name in CLASSES:
                expected = (2, 2) if name != config["varied_class"] else config["ports"][name]
                self.assertEqual(config["ports"][name], expected)
            self.assertNotEqual(config["ports"][config["varied_class"]], (2, 2))

    def test_sweep_preserves_global_contract_and_full_work(self):
        data = run_sweep(scale=1)
        self.assertEqual(data["configuration_count"], 13)
        self.assertEqual(data["workload_count"], 13)
        self.assertEqual(data["result_count"], 169)
        self.assertEqual(data["fixed_bank_count_per_class"], BANKS_PER_CLASS)
        self.assertEqual(data["logical_rac_budget_per_core"], {
            "reads": 80, "writes": 64, "slot_bits": 64
        })
        for row in data["results"]:
            self.assertEqual(row["bank_count_per_class"], 8)
            self.assertIn(row["status"], ("completed", "infeasible"))
            if row["status"] == "completed":
                self.assertTrue(row["completed"])
                self.assertEqual(row["retired_ops"], row["logical_ops"])
            else:
                self.assertTrue(row["reason"])

    def test_ma_variants_include_me512_and_mixed_vec_me512_traces(self):
        data = run_sweep(scale=1)
        names = {row["workload"] for row in data["results"]
                 if row["configuration"].startswith("MA_")}
        self.assertTrue({
            "me512_matrix", "me512_independent_throughput",
            "me512_dependency_chain", "vec_me512_memory_overlap",
        }.issubset(names))


if __name__ == "__main__":
    unittest.main(verbosity=2)
