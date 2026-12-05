"""NEX-T026: class-specific physical RAC port sensitivity tests."""
import unittest

from register_class_port_sweep_t026 import (
    CLASSES, BANKS_PER_CLASS, candidate_profiles, run_sweep,
)


class RegisterClassPortSweepT026(unittest.TestCase):
    def test_da_tracks_highest_read_and_write_port_configuration(self):
        configs = candidate_profiles()
        self.assertEqual(len(configs), 11)
        for config in configs:
            ports = config["ports"]
            max_reads = max(value[0] for value in ports.values())
            max_writes = max(value[1] for value in ports.values())
            self.assertEqual(ports["DA"], (max_reads, max_writes))
            self.assertTrue(config.get("da_tracks_maximum", config["varied_class"] is None))
        self.assertEqual(configs[0]["name"], "uniform_reference_2R2W")
        self.assertEqual(configs[-1]["name"], "DA_4R2W_headroom")

    def test_only_ra_fa_ma_are_independently_varied_and_da_is_propagated(self):
        configs = candidate_profiles()
        for config in configs[1:-1]:
            varied = config["varied_class"]
            self.assertIn(varied, ("RA", "FA", "MA"))
            for name in ("RA", "FA", "MA"):
                if name != varied:
                    self.assertEqual(config["ports"][name], (2, 2))
            requested = config["ports"][varied]
            self.assertIn(requested, ((1, 1), (2, 1), (4, 2)))
            self.assertEqual(
                config["ports"]["DA"],
                (max(2, requested[0]), max(2, requested[1])),
            )

    def test_sweep_preserves_global_contract_and_full_work(self):
        data = run_sweep(scale=1)
        self.assertEqual(data["configuration_count"], 11)
        self.assertEqual(data["workload_count"], 13)
        self.assertEqual(data["result_count"], 143)
        self.assertEqual(data["fixed_bank_count_per_class"], BANKS_PER_CLASS)
        self.assertEqual(data["logical_rac_budget_per_core"], {
            "reads": 80, "writes": 64, "slot_bits": 64
        })
        self.assertTrue(data["da_is_first_stage_data_staging"])
        self.assertEqual(data["da_port_constraint"], "DA read ports and write ports each equal the maximum configured for RA/FA/DA/MA")
        for row in data["results"]:
            self.assertEqual(row["bank_count_per_class"], 8)
            ports = row["ports_per_bank"]
            self.assertEqual(
                ports["DA"],
                {
                    "read": max(v["read"] for v in ports.values()),
                    "write": max(v["write"] for v in ports.values()),
                },
            )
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
