"""NEX-T027: audit destination aliasing introduced by trace allocation reuse.

This is a diagnostic contract, not a physical writeback recommendation. It
reproduces how dead-result reuse can create same-cycle architectural destination
aliases in the T025 synthetic trace allocator.
"""
import unittest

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
    profile.rac_physical_read_ports_per_bank = {name: 2 for name in classes}
    profile.rac_physical_write_ports_per_bank = {name: 2 for name in classes}
    return profile


class RegisterTraceDestinationAliasT027(unittest.TestCase):
    def test_independent_dead_results_reuse_destinations_within_issue_window(self):
        ops = [SIM.Op(seq=i, kind="INT") for i in range(4)]
        trace, summary = T025.build_dependency_trace(ops)
        destinations = [
            (bank, index)
            for op in trace
            for bank, index, _slots in (op.rac_write_accesses or ())
        ]

        self.assertEqual(len(destinations), 4)
        self.assertEqual(len(set(destinations)), 2)
        self.assertEqual(destinations, [("RA", 0), ("RA", 16), ("RA", 0), ("RA", 16)])
        self.assertEqual(summary["operation_count"], 4)

        result = SIM.simulate_stream(trace, _profile())
        self.assertTrue(result["completed"])
        self.assertEqual(result["retired_ops"], 4)
        self.assertEqual(
            result["stall_counters"]["rac_destination_conflict_op_cycles"], 2
        )

    def test_dependency_live_ranges_do_not_alias_while_values_are_live(self):
        ops = [
            SIM.Op(seq=0, kind="INT"),
            SIM.Op(seq=1, kind="INT", deps=(0,)),
            SIM.Op(seq=2, kind="INT", deps=(1,)),
        ]
        trace, _summary = T025.build_dependency_trace(ops)
        first = trace[0].rac_write_accesses[0][:2]
        second = trace[1].rac_write_accesses[0][:2]
        third = trace[2].rac_write_accesses[0][:2]

        self.assertNotEqual(first, second)
        # The first value's final use is op 1, so op 2 may safely reuse it.
        self.assertEqual(first, third)

    def test_audit_scope_is_explicitly_not_a_hardware_port_decision(self):
        profile = _profile()
        self.assertEqual(profile.rac_read_budget, 80)
        self.assertEqual(profile.rac_write_budget, 64)
        self.assertEqual(profile.rac_physical_bank_counts["RA"], 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
