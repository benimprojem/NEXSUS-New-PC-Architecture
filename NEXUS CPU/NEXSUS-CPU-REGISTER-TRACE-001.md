# NEXSUS CPU — Register Access Trace Specification 001

**Document ID:** NEXSUS-CPU-REGISTER-TRACE-001  
**Status:** PLANNED — implementation and CI validation required  
**Purpose:** Validate the fixed 16+16 logical register-group access model and then test physical sub-bank candidates using dependency-bearing workload traces.

## 1. Fixed logical organization

Each 32-entry architectural register class is split into two independent logical access groups:

| Group | Register indices | Example |
|---|---|---|
| G0 | 0–15 | RA0–RA15 |
| G1 | 16–31 | RA16–RA31 |

Apply independently to RA, FA, DA and MA. RB/RC/RD remain views of the corresponding RA entries. The split does not add entries or change architectural names.

The model must support same-cycle operations across the two groups:
- G0 read + G1 write to a different register;
- G1 read + G0 write to a different register;
- distinct writes to G0 and G1 in the same cycle;
- independent reads from G0 and G1 in the same cycle.

The dual-write guarantee is one distinct destination per group. Same-destination multiwrite is prohibited. Additional accesses within one group remain subject to per-group port availability and the shared global RAC budget.

## 2. RAC interaction

The selected global logical budget remains **80 reads + 64 writes per cycle**, in 64-bit lane slots. The 16+16 grouping does not mean 80R/64W per group, nor does it divide the RAC budget into fixed per-class quotas.

Every instruction reserves all source reads and destination writes atomically. Group availability and RAC availability are both required. Wide operands expand normally: each 256-bit MA entry consumes four 64-bit slots; ME512 consumes eight slots per source/destination. FP128 consumes its two FA entries. Loads/stores retain their DA semantics.

## 3. Physical sub-bank baseline

Selected starting topology: **4 physical sub-banks per logical group, 8 per architectural register class, 32 total across RA/FA/DA/MA**. Each physical sub-bank holds four entries from its group. The deterministic baseline mapping is `group × 4 + (index_within_group mod 4)`.

This count is a physical organization baseline, not a per-bank port-count decision. Port replication, read/write ports, operand collection and arbitration must be swept independently. The 80R/64W RAC remains a global logical admission budget.

## 4. Workload-derived traces

Use `build_composite_workload(scale=1)` as the canonical deterministic source without changing logical operations or dependency edges. The NEX-T025 trace builder adds explicit register identities with a deterministic live-range-preserving linear-scan allocator; it is not the production compiler allocator. It records allocator pressure and refuses a trace if 32 entries are insufficient. Workload categories include:
- scalar/control and independent integer streams;
- pointer graph and memory-dependent operations;
- dense numeric tile and streaming transform;
- parallel task/context workloads;
- VEC and ME512 operation streams where present.

Assign virtual destination IDs from operation sequence IDs; dependencies become source IDs. Use a documented deterministic allocation policy with live-range overlap preserved. For each operation, record architectural class, register index, logical group, read/write role, width in 64-bit RAC slots, and cycle/issue identity.

Allocation must use both logical groups rather than mapping every value into one group. Record allocation pressure, live-range peak, spills/reloads (if modeled), per-class operand counts and trace coverage. Do not claim compiler allocator fidelity until emitted by the real compiler allocator.

## 5. Required tests and comparisons

First validate logical semantics with directed tests:
1. G0 read + G1 write in one cycle.
2. G1 read + G0 write in one cycle.
3. G0 and G1 distinct writes in one cycle.
4. G0 and G1 reads in one cycle.
5. reject same-destination dual-write.
6. verify RA/FA/DA/MA isolation and RB/RC/RD aliasing.
7. verify FP128 and MA/ME512 multi-entry footprints crossing or occupying group boundaries.

Then replay the same workload-derived traces against physical candidates (2/4/8/16 sub-banks per register class, equivalent to 1/2/4/8 per logical group; 8 per class / 4 per group is the selected baseline) and documented per-bank port candidates while holding issue width, execution latency, RAC 80R/64W, core count and logical work fixed. Report completed operations, cycles/IPC, per-class/per-group/per-bank stalls, destination conflicts, infeasible footprints, trace coverage and allocation assumptions.

A physical candidate may be ranked only if dependency-bearing workload-derived traces produce measurable differences and all completed candidates retire the same logical work. Preserve G0/G1 separation in physical mapping: `bank = group * (bank_count_per_class / 2) + (index_within_group mod (bank_count_per_class / 2))`. A physical bank count is even; 8 per class means 4 sub-banks per logical group. If they tie, report no ranking and identify the remaining bottleneck. Never use physical sub-bank sweeps to reopen the fixed 16+16 logical partition.

## 6. Non-goals and open items

- No change to 32 architectural entries per class.
- No fixed physical SRAM macro count, placement, area, power or timing claim.
- No fixed number of extra same-group physical ports.
- No compiler-quality claim until traces originate from the real allocator.
- T012 System Fabric remains separate.
