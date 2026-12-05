# NEXSUS CPU — Register Access Trace Specification 001

**Document ID:** NEXSUS-CPU-REGISTER-TRACE-001  
**Status:** PLANNED — trace implementation and CI validation required  
**Purpose:** Replace T019's hand-authored distributed/concentrated patterns with access traces derived from the simulator's existing dependency-bearing workload streams.

## 1. Scope

This test series produces workload-derived register operand identities for physical sub-bank sensitivity. It is a simulator-level trace, not a compiler-generated or hardware-measured trace. It must not be described as an actual NEXSUS compiler register-allocation result until a compiler/allocator pipeline emits the trace directly.

## 2. Source workloads

Use existing deterministic workload builders without changing their logical operations or dependency edges:

- scalar/control and independent integer streams;
- pointer graph and memory-dependent operations;
- dense numeric tile and streaming transform;
- parallel task/context workloads;
- VEC and ME512 operation streams where present.

Record source workload name/revision, source operation count, dependency count, trace count, and any operation excluded from register-file modeling. Preserve all source workload operation counts.

## 3. Trace derivation

1. Assign virtual destination IDs from each operation's sequence ID; each dependency is a virtual source ID.
2. Map source/destination values to the relevant architectural register class using an explicit deterministic allocation policy. Start with a documented round-robin/linear-scan approximation and retain live-range overlap; do not silently reuse a register while a dependent value remains live.
3. Preserve multi-register footprints: FP128 pairs and VEC/ME512 operand slices must expand to all required entries and 64-bit RAC slots.
4. Include operation-class routing (RA, FA, DA, MA) and read/write identity. Loads write DA; stores read DA; scalar integer operations use RA; FP/FMA use FA; VEC/ME512 use MA.
5. Report allocation pressure, spills/reloads if modeled, live-range peak, per-class operand count, and trace coverage. If spill behavior is not modeled, state that explicitly.
6. Produce both a naturally allocated trace and controlled remappings (distributed/concentrated) for sensitivity analysis. Remappings are diagnostics, not allocation claims.

## 4. Required comparison

Run identical trace operations against T018/T019 topology candidates while holding issue width, execution latency, RAC 80R/64W, core count and workload fixed. Report:
- completed/retired operation count;
- cycles and IPC;
- per-class/per-bank read and write port stalls;
- destination conflicts;
- infeasible instruction footprints;
- trace coverage and allocation assumptions.

A candidate may be ranked only if workload-derived traces cause measurable throughput differences and all cases complete the same logical work. If all candidates tie, report no ranking and identify the remaining bottleneck.

## 5. Non-goals and open items

- No physical register-bank count or per-bank port default is selected by this specification.
- No SRAM area, timing, power, replica placement or bypass-network claim.
- No compiler-quality claim until traces originate from the compiler's real allocator.
- T012 System Fabric remains separate; this test does not model Fabric cycle scheduling.
