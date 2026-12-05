#!/usr/bin/env python3
"""NEX-T025: dependency-bearing traces from the canonical CPU workload builder.

The allocator is deterministic and deliberately simple. It preserves source
dependencies and live-range overlap, but is not the production compiler allocator.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("cpu_comparison_sim", HERE / "cpu_comparison_sim.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load cpu_comparison_sim.py")
SIM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = SIM
SPEC.loader.exec_module(SIM)

WORKLOAD_NAMES = (
    "scalar_control", "pointer_graph", "numeric_tile", "streaming",
    "parallel_tasks", "integer_throughput", "fp_throughput",
    "fma_dependency_chain", "vector_throughput",
    "me512_matrix", "me512_independent_throughput",
    "me512_dependency_chain", "vec_me512_memory_overlap",
)
BANK_COUNTS = (2, 4, 8, 16)
PORT_CONFIGS = ((1, 1), (2, 1), (2, 2), (4, 2))


def _result_layout(op):
    kind = op.kind.upper()
    if kind == "LOAD":
        return "DA", max(1, (op.width + 7) // 8)
    if kind in ("INT", "ARITH", "LOGIC", "CMP"):
        return "RA", max(1, (op.exec_width_bits + 63) // 64)
    if kind in ("FP", "FMA"):
        return "FA", max(1, (op.exec_width_bits + 63) // 64)
    if kind == "VEC" or kind.startswith("VEC_") or kind == "ME512":
        return "MA", max(1, (op.exec_width_bits + 255) // 256)
    return None


class _Allocator:
    def __init__(self):
        self.used = {name: set() for name in ("RA", "FA", "DA", "MA")}
        self.mapping = {}
        self.peak = {name: 0 for name in self.used}
        self.group_seen = {name: set() for name in self.used}

    def allocate(self, value_id, bank, width_entries, preference):
        alignment = 2 if bank == "MA" and width_entries == 2 else 1
        groups = (preference, 1 - preference)
        for group in groups:
            start_min, start_max = group * 16, (group + 1) * 16 - width_entries
            for start in range(start_min, start_max + 1):
                if start % alignment:
                    continue
                indices = set(range(start, start + width_entries))
                if not (indices & self.used[bank]):
                    self.used[bank].update(indices)
                    self.mapping[value_id] = (bank, tuple(sorted(indices)))
                    self.group_seen[bank].add(group)
                    self.peak[bank] = max(self.peak[bank], len(self.used[bank]))
                    return
        raise RuntimeError(f"register pressure exceeds 32 entries in {bank} at value {value_id}")

    def release(self, value_id):
        allocation = self.mapping.pop(value_id, None)
        if allocation is None:
            return
        bank, indices = allocation
        self.used[bank].difference_update(indices)


def build_dependency_trace(ops):
    """Attach explicit register identities while preserving original deps/seq."""
    last_use = {}
    for position, op in enumerate(ops):
        for dep in op.deps:
            last_use[dep] = position

    allocator = _Allocator()
    traced = []
    for position, op in enumerate(ops):
        read_accesses = []
        for dep in op.deps:
            allocation = allocator.mapping.get(dep)
            if allocation is None:
                continue
            bank, indices = allocation
            slots_per_entry = 4 if bank == "MA" else 1
            read_accesses.extend((bank, index, slots_per_entry) for index in indices)

        # Inputs whose final use is this operation can be reclaimed before
        # allocating the result; their read identities have already been copied.
        for dep in set(op.deps):
            if last_use.get(dep) == position:
                allocator.release(dep)

        layout = _result_layout(op)
        write_accesses = []
        # A result with no consumer is a sink, not an architectural register
        # write. Keep the operation in the trace (so execution/retirement work
        # is preserved), but do not allocate a destination that can create a
        # synthetic same-cycle WAW conflict. Values with consumers retain their
        # full live range and receive ordinary architectural register identities.
        if layout is not None and op.seq in last_use:
            bank, width_entries = layout
            allocator.allocate(op.seq, bank, width_entries, position & 1)
            _bank, indices = allocator.mapping[op.seq]
            slots_per_entry = 4 if bank == "MA" else 1
            write_accesses = [(bank, index, slots_per_entry) for index in indices]

        traced.append(replace(
            op,
            rac_reads=sum(item[2] for item in read_accesses),
            rac_writes=sum(item[2] for item in write_accesses),
            rac_read_accesses=tuple(read_accesses),
            rac_write_accesses=tuple(write_accesses),
        ))


    return traced, {
        "operation_count": len(ops),
        "dependency_edges": sum(len(op.deps) for op in ops),
        "explicit_read_operations": sum(bool(op.rac_read_accesses) for op in traced),
        "explicit_write_operations": sum(bool(op.rac_write_accesses) for op in traced),
        "dead_result_sinks": sum(
            _result_layout(op) is not None and op.seq not in last_use for op in ops
        ),
        "peak_live_register_entries": allocator.peak,
        "logical_groups_used": {name: sorted(groups) for name, groups in allocator.group_seen.items()},
        "allocator": "deterministic linear-scan, live-range preserving; not compiler allocator",
    }


def run_sweep(scale=1):
    if scale < 1:
        raise ValueError("scale must be >= 1")
    workloads = SIM.build_composite_workload(scale=scale)
    traces = {}
    summaries = {}
    for name in WORKLOAD_NAMES:
        if name not in workloads:
            raise ValueError(f"canonical workload missing: {name}")
        traces[name], summaries[name] = build_dependency_trace(workloads[name])

    rows = []
    for workload_name, trace in traces.items():
        for banks in BANK_COUNTS:
            for read_ports, write_ports in PORT_CONFIGS:
                profile = SIM.profile_from_dict(SIM.PROFILES["nexus_balanced_128"])
                profile.core_count = 1
                profile.frontend = profile.dispatch = profile.issue = 16
                profile.rac_physical_read_ports = None
                profile.rac_physical_write_ports = None
                profile.rac_physical_bank_counts = {
                    name: banks for name in ("RA", "FA", "DA", "MA")
                }
                profile.rac_physical_read_ports_per_bank = {
                    name: read_ports for name in ("RA", "FA", "DA", "MA")
                }
                profile.rac_physical_write_ports_per_bank = {
                    name: write_ports for name in ("RA", "FA", "DA", "MA")
                }
                row = {
                    "workload": workload_name,
                    "bank_count_per_class": banks,
                    "banks_per_logical_group": banks // 2,
                    "read_ports_per_bank": read_ports,
                    "write_ports_per_bank": write_ports,
                    "logical_ops": len(trace),
                    "dependency_edges": summaries[workload_name]["dependency_edges"],
                    "status": None,
                }
                try:
                    result = SIM.simulate_stream(trace, profile)
                    row.update({
                        "cycles": result["cycles"],
                        "retired_ops": result["retired_ops"],
                        "completed": result["completed"],
                        "ipc": result["ipc"],
                        "physical_read_port_stalls": result["stall_counters"]["rac_physical_read_port_blocked_op_cycles"],
                        "physical_write_port_stalls": result["stall_counters"]["rac_physical_write_port_blocked_op_cycles"],
                        "destination_conflict_stalls": result["stall_counters"]["rac_destination_conflict_op_cycles"],
                    })
                    row["status"] = "completed" if result["completed"] else "incomplete"
                except ValueError as exc:
                    row["status"] = "infeasible"
                    row["reason"] = str(exc)
                rows.append(row)

    return {
        "experiment": "NEX-T025 dependency-bearing canonical workload register trace sweep",
        "model_only": True,
        "compiler_allocator_fidelity": False,
        "logical_rac_budget_per_core": {"reads": 80, "writes": 64, "slot_bits": 64},
        "logical_groups": {"G0": [0, 15], "G1": [16, 31]},
        "physical_bank_counts_per_class": list(BANK_COUNTS),
        "mapping": "group * (bank_count/2) + (index_within_group mod (bank_count/2))",
        "port_configurations": [{"read_ports": r, "write_ports": w} for r, w in PORT_CONFIGS],
        "scale": scale,
        "workload_summaries": summaries,
        "result_count": len(rows),
        "results": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = run_sweep(args.scale)
    rendered = json.dumps(data, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    if args.json or not args.output:
        print(rendered)


if __name__ == "__main__":
    main()
