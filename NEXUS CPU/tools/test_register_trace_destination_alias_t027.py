"""NEX-T027: attribute synthetic destination conflicts in T025 traces.

Dead results remain executable/retirable operations but are represented as
non-architectural sinks. Values with consumers keep live-range-safe register
identities. This is a deterministic trace-model contract, not RTL proof.
"""
import unittest
from dataclasses import replace

import register_workload_trace_sweep_t025 as T025

SIM = T025.SIM


def _profile():
    profile = SIM.profile_from_dict(SIM.PROFILES["nexus_balanced_128"])
    profile.core_count = 1
    profile.frontend = profile.dispatch = profile.issue = 16
    profile.units["INT"] = 16
    profile.latency["INT"] = 1
    profile.rac_read_budget = 80
    profile.rac_write_budget = 64
    classes = ("RA", "FA", "DA", "MA")
    profile.rac_physical_bank_counts = {name: 8 for name in classes}
    profile.rac_physical_read_ports_per_bank = {
        name: {"RA": 2, "FA": 2, "DA": 4, "MA": 4}[name]
        for name in classes
    }
    profile.rac_physical_write_ports_per_bank = {name: 2 for name in classes}
    return profile


class RegisterTraceDestinationAliasT027(unittest.TestCase):
    def test_dead_results_are_sinks_not_architectural_writes(self):
        ops = [SIM.Op(seq=i, kind="INT") for i in range(4)]
        trace, summary = T025.build_dependency_trace(ops)

        self.assertEqual(summary["dead_result_sinks"], 4)
        self.assertEqual(summary["explicit_write_operations"], 0)
        self.assertTrue(all(not op.rac_write_accesses for op in trace))
        self.assertTrue(all(op.rac_writes == 0 for op in trace))

        result = SIM.simulate_stream(trace, _profile())
        self.assertTrue(result["completed"])
        self.assertEqual(result["retired_ops"], 4)
        self.assertEqual(
            result["stall_counters"]["rac_destination_conflict_op_cycles"], 0
        )

    def test_dependency_live_ranges_do_not_alias_while_values_are_live(self):
        ops = [
            SIM.Op(seq=0, kind="INT"),
            SIM.Op(seq=1, kind="INT"),
            SIM.Op(seq=2, kind="INT", deps=(0,)),
            SIM.Op(seq=3, kind="INT", deps=(1,)),
        ]
        trace, _summary = T025.build_dependency_trace(ops)
        first = trace[0].rac_write_accesses[0][:2]
        second = trace[1].rac_write_accesses[0][:2]
        third = trace[2].rac_write_accesses[0][:2]
        fourth = trace[3].rac_write_accesses[0][:2]

        self.assertNotEqual(first, second)
        self.assertEqual(first, third)
        self.assertEqual(second, fourth)

    def test_same_cycle_duplicate_committed_destinations_still_conflict(self):
        ops = [
            SIM.Op(seq=0, kind="INT"),
            SIM.Op(seq=1, kind="INT"),
            SIM.Op(seq=2, kind="INT", deps=(0,)),
            SIM.Op(seq=3, kind="INT", deps=(1,)),
        ]
        trace, _summary = T025.build_dependency_trace(ops)
        duplicate = trace[0].rac_write_accesses
        trace[1] = replace(
            trace[1],
            rac_write_accesses=duplicate,
            rac_writes=trace[0].rac_writes,
        )

        result = SIM.simulate_stream(trace, _profile())
        self.assertTrue(result["completed"])
        self.assertEqual(result["retired_ops"], 4)
        self.assertGreaterEqual(
            result["stall_counters"]["rac_destination_conflict_op_cycles"], 1
        )

    def test_corrected_thirteen_workload_replay_has_no_synthetic_waw(self):
        workloads = SIM.build_composite_workload(scale=1)
        aggregate_conflicts = 0
        total_ops = 0

        for name in T025.WORKLOAD_NAMES:
            with self.subTest(workload=name):
                trace, summary = T025.build_dependency_trace(workloads[name])
                result = SIM.simulate_stream(trace, _profile())
                self.assertTrue(result["completed"], name)
                self.assertEqual(result["retired_ops"], len(trace), name)
                self.assertGreaterEqual(summary["dead_result_sinks"], 0)
                aggregate_conflicts += result["stall_counters"][
                    "rac_destination_conflict_op_cycles"
                ]
                total_ops += len(trace)

        self.assertEqual(len(T025.WORKLOAD_NAMES), 13)
        self.assertGreater(total_ops, 0)
        self.assertEqual(aggregate_conflicts, 0)

    def test_audit_scope_is_not_a_hardware_port_decision(self):
        profile = _profile()
        self.assertEqual(profile.rac_read_budget, 80)
        self.assertEqual(profile.rac_write_budget, 64)
        self.assertEqual(profile.rac_physical_bank_counts["RA"], 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
