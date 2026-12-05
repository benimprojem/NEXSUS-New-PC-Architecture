"""NEX-T025: dependency-bearing register trace and group-preserving bank map tests."""
import unittest

import cpu_comparison_sim as sim
from register_workload_trace_sweep_t025 import (
    WORKLOAD_NAMES, build_dependency_trace, run_sweep,
)


class RegisterWorkloadTraceT025(unittest.TestCase):
    def test_physical_mapping_keeps_logical_groups_disjoint(self):
        for count in (2, 4, 8, 16):
            g0 = {sim.register_physical_subbank(i, count) for i in range(16)}
            g1 = {sim.register_physical_subbank(i, count) for i in range(16, 32)}
            self.assertEqual(len(g0), count // 2)
            self.assertEqual(len(g1), count // 2)
            self.assertTrue(g0.isdisjoint(g1))
        for count in (0, 1, 3, 5):
            with self.assertRaises(ValueError):
                sim.register_physical_subbank(0, count)

    def test_canonical_workloads_produce_dependency_preserving_register_traces(self):
        workloads = sim.build_composite_workload(scale=1)
        self.assertEqual(set(WORKLOAD_NAMES) - set(workloads), set())
        dependency_total = 0
        class_groups = {name: set() for name in ("RA", "FA", "DA", "MA")}
        for name in WORKLOAD_NAMES:
            trace, summary = build_dependency_trace(workloads[name])
            self.assertEqual(len(trace), len(workloads[name]), name)
            self.assertEqual(
                [op.deps for op in trace],
                [op.deps for op in workloads[name]],
                name,
            )
            self.assertEqual(
                sum(len(op.deps) for op in trace),
                summary["dependency_edges"],
                name,
            )
            dependency_total += summary["dependency_edges"]
            for op in trace:
                for bank, index, _slots in (op.rac_read_accesses or ()):
                    class_groups[bank].add(index // 16)
                for bank, index, _slots in (op.rac_write_accesses or ()):
                    class_groups[bank].add(index // 16)
        self.assertGreater(dependency_total, 0)
        # ME512 traces must exercise the MA register class, including the
        # 512-bit operand footprint and dependent accumulator paths.
        for name in ("me512_matrix", "me512_independent_throughput",
                     "me512_dependency_chain", "vec_me512_memory_overlap"):
            trace, summary = build_dependency_trace(workloads[name])
            if name == "me512_independent_throughput":
                # This canonical kernel has no explicit producer/consumer
                # edges, so it intentionally has no allocated architectural
                # source or destination registers. Its operation-level RAC
                # footprint still represents the ME512 unit's 512-bit demand.
                me_ops = [op for op in trace if op.kind.upper() == "ME512"]
                self.assertTrue(me_ops, name)
                self.assertTrue(all(op.exec_width_bits == 512 for op in me_ops), name)
                self.assertTrue(all(op.rac_reads == 16 and op.rac_writes == 8
                                   for op in me_ops), name)
            else:
                self.assertTrue(any(
                    access[0] == "MA"
                    for op in trace
                    for access in (op.rac_read_accesses or ()) + (op.rac_write_accesses or ())
                ), name)
        me512_trace, _ = build_dependency_trace(workloads["me512_dependency_chain"])
        me512_ops = [op for op in me512_trace if op.kind.upper() == "ME512"]
        self.assertTrue(me512_ops)
        self.assertTrue(all(op.exec_width_bits == 512 for op in me512_ops))
        # A 512-bit ME512 operand occupies an aligned pair of 256-bit MA
        # entries, i.e. eight 64-bit logical RAC slots per source/result.
        self.assertTrue(any(op.rac_writes == 8 for op in me512_ops))
        self.assertTrue(any(op.rac_reads == 8 for op in me512_ops))
        for op in me512_ops:
            for accesses, slots in ((op.rac_read_accesses or (), op.rac_reads or 0),
                                    (op.rac_write_accesses or (), op.rac_writes or 0)):
                if accesses:
                    self.assertEqual(len(accesses), 2)
                    self.assertEqual([entry[1] for entry in accesses],
                                     list(range(accesses[0][1], accesses[0][1] + 2)))
                    self.assertEqual(sum(entry[2] for entry in accesses), slots)
                    self.assertEqual({entry[2] for entry in accesses}, {4})
        self.assertEqual(class_groups["RA"], {0, 1})
        self.assertEqual(class_groups["FA"], {0, 1})
        self.assertEqual(class_groups["DA"], {0, 1})
        self.assertEqual(class_groups["MA"], {0, 1})

    def test_sweep_keeps_workload_and_rac_budget_constant(self):
        data = run_sweep(scale=1)
        self.assertEqual(data["result_count"], len(WORKLOAD_NAMES) * 4 * 4)
        self.assertEqual(data["logical_rac_budget_per_core"], {
            "reads": 80, "writes": 64, "slot_bits": 64
        })
        for row in data["results"]:
            self.assertIn(row["status"], ("completed", "infeasible"))
            if row["status"] == "completed":
                self.assertEqual(row["retired_ops"], row["logical_ops"])
                self.assertTrue(row["completed"])
            else:
                self.assertTrue(row["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
