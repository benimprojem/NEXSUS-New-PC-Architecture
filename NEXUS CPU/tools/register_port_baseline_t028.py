#!/usr/bin/env python3
"""NEX-T028: validate the selected non-uniform register-port baseline.

Selected per physical sub-bank: RA/FA=2R/2W, DA/MA=4R/2W.
This is an architecture/model baseline, not silicon validation.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "register_workload_trace_sweep_t025", HERE / "register_workload_trace_sweep_t025.py"
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load NEX-T025 trace builder")
T025 = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = T025
SPEC.loader.exec_module(T025)
SIM = T025.SIM

CLASSES = ("RA", "FA", "DA", "MA")
BANKS_PER_CLASS = 8
SELECTED_PORTS = {
    "RA": {"read": 2, "write": 2},
    "FA": {"read": 2, "write": 2},
    "DA": {"read": 4, "write": 2},
    "MA": {"read": 4, "write": 2},
}


def run_validation(scale: int = 1) -> dict:
    if scale < 1:
        raise ValueError("scale must be >= 1")
    workloads = SIM.build_composite_workload(scale=scale)
    rows = []
    summaries = {}
    for name in T025.WORKLOAD_NAMES:
        if name not in workloads:
            raise ValueError(f"canonical workload missing: {name}")
        trace, summary = T025.build_dependency_trace(workloads[name])
        summaries[name] = summary
        profile = SIM.profile_from_dict(SIM.PROFILES["nexus_balanced_128"])
        profile.core_count = 1
        profile.frontend = profile.dispatch = profile.issue = 16
        profile.rac_physical_read_ports = None
        profile.rac_physical_write_ports = None
        profile.rac_physical_bank_counts = {key: BANKS_PER_CLASS for key in CLASSES}
        profile.rac_physical_read_ports_per_bank = {
            key: SELECTED_PORTS[key]["read"] for key in CLASSES
        }
        profile.rac_physical_write_ports_per_bank = {
            key: SELECTED_PORTS[key]["write"] for key in CLASSES
        }
        result = SIM.simulate_stream(trace, profile)
        rows.append({
            "workload": name,
            "logical_ops": len(trace),
            "retired_ops": result["retired_ops"],
            "completed": result["completed"],
            "cycles": result["cycles"],
            "ipc": result["ipc"],
            "physical_read_port_stalls": result["stall_counters"]["rac_physical_read_port_blocked_op_cycles"],
            "physical_write_port_stalls": result["stall_counters"]["rac_physical_write_port_blocked_op_cycles"],
            "destination_conflict_stalls": result["stall_counters"]["rac_destination_conflict_op_cycles"],
            "status": "completed" if result["completed"] else "incomplete",
        })
    return {
        "test_id": "NEX-T028",
        "experiment": "selected non-uniform physical register-port baseline validation",
        "model_only": True,
        "architecture_baseline_selected": True,
        "physical_silicon_validated": False,
        "bank_count_per_class": BANKS_PER_CLASS,
        "ports_per_bank": SELECTED_PORTS,
        "logical_rac_budget_per_core": {"reads": 80, "writes": 64, "slot_bits": 64},
        "logical_groups": {"G0": [0, 15], "G1": [16, 31]},
        "physical_mapping": "group * 4 + (index_within_group mod 4)",
        "workload_count": len(rows),
        "result_count": len(rows),
        "workload_summaries": summaries,
        "results": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", type=int, default=1)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    data = run_validation(args.scale)
    payload = json.dumps(data, indent=2, sort_keys=True)
    if args.json:
        args.json.write_text(payload + "\\n", encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
