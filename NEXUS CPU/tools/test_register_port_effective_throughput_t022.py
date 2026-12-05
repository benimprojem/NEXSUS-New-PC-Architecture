#!/usr/bin/env python3
"""NEX-T022: prove physical RAC port contention changes effective throughput."""
import unittest

from register_subbank_topology_sweep import SIM


def build_workload(pattern: str, count: int = 256):
    ops = []
    for seq in range(count):
        if pattern == "distributed":
            bank_a = seq % 8
            bank_b = (seq + 1) % 8
            reads = (("RA", bank_a, 1), ("RA", bank_b + 8, 1))
            destination = seq % 32
        elif pattern == "concentrated":
            reads = (("RA", 0, 1), ("RA", 8, 1))
            destination = (seq % 4) * 8
        elif pattern in ("write_distributed", "write_concentrated"):
            # Keep architectural destinations unique within the active window.
            # Concentrated mode maps each logical 16-entry group to its single
            # physical sub-bank; distributed mode maps them across eight banks.
            reads = (("FA", seq % 8, 1), ("FA", (seq + 1) % 8 + 8, 1))
            destination = seq % 32
        else:
            raise ValueError("unknown pattern")
        ops.append(SIM.Op(
            seq, "LOGIC", rac_reads=2, rac_writes=1,
            rac_read_accesses=reads,
            rac_write_accesses=(("RA", destination, 1),),
            label=f"T022 {pattern} independent logic op",
        ))
    return ops


def run_case(pattern: str):
    profile = SIM.profile_from_dict(SIM.PROFILES["nexus_balanced_128"])
    profile.frontend = profile.dispatch = profile.issue = 16
    profile.retire = 8
    profile.scheduler_entries = 256
    profile.rob = 512
    profile.rac_physical_bank_counts = {name: 8 for name in ("RA", "FA", "DA", "MA")}
    if pattern == "write_concentrated":
        profile.rac_physical_bank_counts["RA"] = 2  # one physical sub-bank per logical group
    profile.rac_physical_read_ports_per_bank = {name: 2 for name in ("RA", "FA", "DA", "MA")}
    profile.rac_physical_write_ports_per_bank = {name: 1 for name in ("RA", "FA", "DA", "MA")}
    return SIM.simulate_stream(build_workload(pattern), profile)


class RegisterPortEffectiveThroughputT022Tests(unittest.TestCase):
    def test_read_port_conflicts_reduce_throughput(self):
        distributed = run_case("distributed")
        concentrated = run_case("concentrated")
        for result in (distributed, concentrated):
            self.assertTrue(result["completed"])
            self.assertEqual(result["retired_ops"], 256)
        self.assertGreater(concentrated["cycles"], distributed["cycles"])
        self.assertLess(concentrated["ipc"], distributed["ipc"])
        self.assertGreater(
            concentrated["stall_counters"]["rac_physical_read_port_blocked_op_cycles"],
            distributed["stall_counters"]["rac_physical_read_port_blocked_op_cycles"],
        )

    def test_write_port_conflicts_reduce_throughput(self):
        distributed = run_case("write_distributed")
        concentrated = run_case("write_concentrated")
        for result in (distributed, concentrated):
            self.assertTrue(result["completed"])
            self.assertEqual(result["retired_ops"], 256)
        self.assertGreater(concentrated["cycles"], distributed["cycles"])
        self.assertLess(concentrated["ipc"], distributed["ipc"])
        self.assertGreater(
            concentrated["stall_counters"]["rac_physical_write_port_blocked_op_cycles"],
            distributed["stall_counters"]["rac_physical_write_port_blocked_op_cycles"],
        )


if __name__ == "__main__":
    unittest.main()
