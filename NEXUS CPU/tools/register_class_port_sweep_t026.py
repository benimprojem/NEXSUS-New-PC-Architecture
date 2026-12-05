#!/usr/bin/env python3
"""NEX-T026: measure class-specific RAC ports with DA as the mandatory floor.

DA receives first-stage data, so its read/write ports must each equal the
maximum required by any register class. Vary RA, FA and MA independently;
propagate each increase to DA. Include a DA-only 4R/2W case.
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
REFERENCE = (2, 2)
PORT_OPTIONS = ((1, 1), (2, 1), (2, 2), (4, 2))


def candidate_profiles():
    """Reference plus class variants; DA always tracks the per-direction maximum."""
    configs = [{
        "name": "uniform_reference_2R2W",
        "ports": {name: REFERENCE for name in CLASSES},
        "varied_class": None,
    }]
    for register_class in ("RA", "FA", "MA"):
        for read_ports, write_ports in PORT_OPTIONS:
            if (read_ports, write_ports) == REFERENCE:
                continue
            ports = {name: REFERENCE for name in CLASSES}
            ports[register_class] = (read_ports, write_ports)
            # DA is the first data-staging destination and cannot be weaker
            # than the highest configured read or write capability elsewhere.
            ports["DA"] = (
                max(ports[name][0] for name in CLASSES),
                max(ports[name][1] for name in CLASSES),
            )
            configs.append({
                "name": f"{register_class}_{read_ports}R{write_ports}W_DA{ports['DA'][0]}R{ports['DA'][1]}W",
                "ports": ports,
                "varied_class": register_class,
                "da_tracks_maximum": True,
            })
    # Explicit DA headroom point: other classes stay at the reference.
    da_ports = {name: REFERENCE for name in CLASSES}
    da_ports["DA"] = (4, 2)
    configs.append({
        "name": "DA_4R2W_headroom",
        "ports": da_ports,
        "varied_class": "DA",
        "da_tracks_maximum": True,
    })
    return configs


def run_sweep(scale=1):
    if scale < 1:
        raise ValueError("scale must be >= 1")
    workloads = SIM.build_composite_workload(scale=scale)
    traces = {}
    summaries = {}
    for name in T025.WORKLOAD_NAMES:
        if name not in workloads:
            raise ValueError(f"canonical workload missing: {name}")
        traces[name], summaries[name] = T025.build_dependency_trace(workloads[name])

    rows = []
    configs = candidate_profiles()
    for config in configs:
        read_map = {name: config["ports"][name][0] for name in CLASSES}
        write_map = {name: config["ports"][name][1] for name in CLASSES}
        for workload_name, trace in traces.items():
            profile = SIM.profile_from_dict(SIM.PROFILES["nexus_balanced_128"])
            profile.core_count = 1
            profile.frontend = profile.dispatch = profile.issue = 16
            profile.rac_physical_read_ports = None
            profile.rac_physical_write_ports = None
            profile.rac_physical_bank_counts = {name: BANKS_PER_CLASS for name in CLASSES}
            profile.rac_physical_read_ports_per_bank = read_map
            profile.rac_physical_write_ports_per_bank = write_map
            row = {
                "configuration": config["name"],
                "varied_class": config["varied_class"],
                "ports_per_bank": {
                    name: {"read": config["ports"][name][0],
                           "write": config["ports"][name][1]} for name in CLASSES
                },
                "workload": workload_name,
                "bank_count_per_class": BANKS_PER_CLASS,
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
                    "rac_read_budget_stalls": result["stall_counters"]["rac_read_budget_blocked_op_cycles"],
                    "rac_write_budget_stalls": result["stall_counters"]["rac_write_budget_blocked_op_cycles"],
                })
                row["status"] = "completed" if result["completed"] else "incomplete"
            except ValueError as exc:
                row["status"] = "infeasible"
                row["reason"] = str(exc)
            rows.append(row)

    return {
        "experiment": "NEX-T026 register-class-specific physical RAC port sensitivity",
        "model_only": True,
        "architecture_defaults_selected": False,\n        "da_port_constraint": "DA read ports and write ports each equal the maximum configured for RA/FA/DA/MA",\n        "da_is_first_stage_data_staging": True,
        "compiler_allocator_fidelity": False,
        "fixed_bank_count_per_class": BANKS_PER_CLASS,
        "logical_rac_budget_per_core": {"reads": 80, "writes": 64, "slot_bits": 64},
        "logical_groups": {"G0": [0, 15], "G1": [16, 31]},
        "physical_mapping": "group * 4 + (index_within_group mod 4)",
        "port_options_tested": [{"read": r, "write": w} for r, w in PORT_OPTIONS],
        "classes": list(CLASSES),
        "configuration_count": len(configs),
        "workload_count": len(traces),
        "result_count": len(rows),
        "workload_summaries": summaries,
        "configurations": configs,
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
