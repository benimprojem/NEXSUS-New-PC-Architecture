# NEXSUS CPU — Register Access Trace Specification 001

**Document ID:** NEXSUS-CPU-REGISTER-TRACE-001  
**Status:** ACTIVE — logical grouping validated; physical topology sensitivity under evaluation  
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

Selected topology: **4 physical sub-banks per logical group, 8 per architectural register class, 32 total across RA/FA/DA/MA**. Each physical sub-bank holds four entries from its group. The deterministic baseline mapping is `group × 4 + (index_within_group mod 4)`.

**Selected per-sub-bank port baseline (NEX-T028):** RA=2R/2W, FA=2R/2W, DA=4R/2W, MA=4R/2W. Each physical sub-bank in the class receives the stated independent read/write port count. DA read capacity tracks the maximum configured class read capacity (4R); write capacity remains 2W. The 80R/64W RAC remains a global logical admission budget, dynamically shared across classes. This is the architecture/model baseline; physical macro implementation, timing, area and power remain unvalidated.

## 4. Workload-derived traces

Use `build_composite_workload(scale=1)` as the canonical deterministic source without changing logical operations or dependency edges. The NEX-T025 trace builder adds explicit register identities with a deterministic live-range-preserving linear-scan allocator; it is not the production compiler allocator. It records allocator pressure and refuses a trace if 32 entries are insufficient. Workload categories include:
- scalar/control and independent integer streams;
- pointer graph and memory-dependent operations;
- dense numeric tile and streaming transform;
- parallel task/context workloads;
- VEC and ME512 matrix, independent-throughput, dependency-chain and mixed memory-overlap workloads.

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

Then replay the same workload-derived traces against physical candidates (2/4/8/16 sub-banks per register class, equivalent to 1/2/4/8 per logical group; 8 per class / 4 per group is the selected topology) and documented per-bank port candidates while holding issue width, execution latency, RAC 80R/64W, core count and logical work fixed. The currently selected port map is RA/FA=2R/2W and DA/MA=4R/2W per sub-bank. The current CI extension includes 13 workload families × 4 bank counts × 4 port configurations = 208 candidates. Report completed operations, cycles/IPC, per-class/per-group/per-bank stalls, destination conflicts, infeasible footprints, trace coverage and allocation assumptions.

A physical candidate may be ranked only if dependency-bearing workload-derived traces produce measurable differences and all completed candidates retire the same logical work. Preserve G0/G1 separation in physical mapping: `bank = group * (bank_count_per_class / 2) + (index_within_group mod (bank_count_per_class / 2))`. A physical bank count is even; 8 per class means 4 sub-banks per logical group. If they tie, report no ranking and identify the remaining bottleneck. Never use physical sub-bank sweeps to reopen the fixed 16+16 logical partition.

## 6. Validated model observations (CI #590, #593 and #594)

The first 9-workload artifact (CI #590; 144 candidates, before the explicit ME512 extension) showed:
- 1R/1W caused measurable read-port stalls in scalar/control (129) and pointer-graph (12); 2R/1W removed those stalls and reduced the scalar case from 251 to 132 cycles and pointer graph from 8725 to 8713 cycles.
- A 64-byte LOAD result occupies eight 64-bit DA entries in this trace model. Under the group-preserving mapping, 8 banks/class maps those eight entries to two writes per DA sub-bank; 1W candidates are infeasible for numeric-tile, streaming and parallel-task traces. 2W allows 8-bank candidates to complete.
- 16 banks/class (eight/group) can spread the same DA write footprint across one write per bank, allowing 1W. For numeric_tile, 8-bank/2R2W completed in 297 cycles; 16-bank/1R1W completed in 298 cycles but incurred 63 read-port stalls. 16-bank/2R1W completed in 296 cycles.
- Streaming and parallel-task cycle counts were equal across the feasible 8-bank/2W and 16-bank/1W+ candidates. This indicates the model's memory/issue bottlenecks dominate those cases once the DA write footprint is admissible.

CI #593 extended the same sweep to 13 workload families and 208 candidates. The ME512-inclusive findings are:
- `me512_matrix`: 8 banks/class + 2R/2W completes in 517 cycles; 8-bank candidates with 1W are infeasible due to DA load write concentration. 16 banks/class + 1R/1W is feasible at the same cycle count.
- `me512_independent_throughput`: 132 cycles for all feasible candidates; 2 banks/class requires 2W because two MA writes target one physical sub-bank.
- `me512_dependency_chain`: 513 cycles for all feasible candidates; the dependent chain is latency-bound in this model, not bank-count-bound.
- `vec_me512_memory_overlap`: 8 banks/class + 2R/2W completes in 437 cycles and incurs 1195 read-port stalls. 8 banks + 4R/2W and 16 banks + 2R/1W both complete in 405 cycles with zero read-port stalls. This is the clearest evidence that 2R per bank is not enough for the heaviest mixed workload under the current 8-bank mapping.
- The separate 32-case sub-bank topology sweep has a 142-cycle completion floor for all completed candidates. Its cycle values cannot rank topologies. Use feasibility, issue peak and conflict counters instead. Under distributed access, 8-bank 2R/2W records 9 read stalls, 0 write stalls and 1 destination conflict; 8-bank 4R/2W removes read stalls. Concentrated patterns still show destination-conflict pressure, so increasing bank count alone cannot replace destination/writeback arbitration.

**Current topology conclusion:** retain 8 physical sub-banks per class / 4 per logical group and the NEX-T028 non-uniform per-sub-bank map (RA/FA=2R/2W, DA/MA=4R/2W) as the selected architecture/model baseline. The heaviest mixed VEC+ME512 workload motivates a follow-up comparison of (A) 8 banks/class at 4R/2W and (B) 16 banks/class at 2R/1W. Compare port/macro cost, per-class demand, issue throughput and conflict counters before selecting. Do not claim that either model configuration is a physical implementation recommendation.

The explicit 512-bit footprint guard passed in CI #594: each ME512 source/result is verified as two adjacent MA entries, each contributing four 64-bit slots, for eight RAC slots total. These are deterministic simulator observations, not silicon timing or a final port/macro selection.

## 7. Class-specific physical port sensitivity (NEX-T026 — VALID, CI #47489260732)

The uniform 2R/2W baseline is not assumed to be optimal for every architectural register class. NEX-T026 holds the 8-sub-bank-per-class mapping, G0/G1-preserving physical mapping, 80R/64W logical RAC budget, issue width, dependency traces and logical operations constant. It varies only one class at a time around the uniform 2R/2W reference:

- RA: scalar integer/address/control pressure;
- FA: FP/FMA source and result pressure;
- DA: LOAD destination and STORE source pressure, including 64-byte transfer footprints;
- MA: VEC/ME512 wide operand pressure, including aligned 512-bit pairs.

Candidates vary RA, FA and MA across 1R/1W, 2R/1W and 4R/2W around the 2R/2W reference. DA is a mandatory floor: its read-port count and write-port count each equal the maximum configured for any class. Therefore any RA/FA/MA increase propagates to DA; DA is never tested below the strongest other class. A DA-only 4R/2W headroom point is also included. The resulting 11 unique port configurations are replayed across all 13 T025 workload families (143 cases). This respects the data-staging path while still exposing the cost/performance trade-off of class-specific RA/FA/MA provisioning.

The validated artifact contains 143/143 completed rows, all retiring their full logical operation count. Against the uniform 2R/2W reference, RA 1R/1W increases scalar_control from 132 to 251 cycles with 129 read-port stalls; FA 1R/1W changes numeric_tile from 297 to 298 cycles and adds 51 read stalls. 2R/1W candidates show no cycle changes and the sweep records no physical write-port stalls.

Any 4R/2W increase in RA, FA or MA propagates to DA, so those candidates all produce the same result as the DA-only 4R/2W headroom point. The mixed VEC+ME512 trace improves from 437 to 405 cycles and removes 1195 read-port stalls; numeric_tile improves from 297 to 296 cycles. This is evidence for stronger DA read service in this trace model, not independent evidence that RA/FA/MA need 4R/2W. The reference still records 110,566 aggregate destination-conflict stalls across all 13 traces; destination/writeback arbitration is a separate open bottleneck.

CI #47489260732 (commit `ebf200972a4a7ba07204c5b939828039f12d1299`) passed the complete workflow (44/44 steps). Artifact `nexus-cpu-comparison-results` ID `15919118923` contains `nexus-register-class-ports-t026.json`. Status is VALID for deterministic model coverage and sensitivity only. No physical default is selected; no silicon macro area, power, timing or production compiler fidelity is claimed.

## 8. Non-goals and open items

- No change to 32 architectural entries per class.
- No fixed physical SRAM macro count, placement, area, power or timing claim.
- No fixed number of extra same-group physical ports.
- No compiler-quality claim until traces originate from the real allocator.
- T012 System Fabric remains separate.


## 8. Selected non-uniform port baseline (NEX-T028 — VALID, CI #47492863561)

The approved baseline is applied per physical sub-bank:

| Class | Read ports | Write ports |
|---|---:|---:|
| RA | 2 | 2 |
| FA | 2 | 2 |
| DA | 4 | 2 |
| MA | 4 | 2 |

- 8 physical sub-banks per class; 4 per logical group; G0/G1 mapping unchanged.
- Global logical RAC remains 80R/64W; it is not multiplied by the physical port counts.
- DA read ports equal the maximum configured read capacity among RA/FA/DA/MA. All classes retain 2 write ports.
- NEX-T028 replays all 13 T025 dependency-bearing workloads with this exact map; all 13 completed and fully retired in CI #47492863561 (46/46 steps). The artifact records zero physical read/write port stalls; destination-conflict interpretation remains under T027 and is not treated as port demand.
- T026 remains the historical uniform-reference sensitivity experiment; its results are not rewritten to match the new baseline.
- This selection does not claim SRAM macro feasibility, silicon timing, area, power or production compiler allocator fidelity.


## 9. Demand-shaped RAC allocation (NEX-T029)

The 80R/64W values are the **maximum aggregate logical service envelope per core per cycle**, not fixed per-class or per-region allotments. The allocator grants complete instruction footprints according to ready demand and age. Capacity unused by one class/region is immediately available to another; no class receives a reserved slice or fixed minimum quota.

Valid logical request shapes include 4R/4W and 2R/8W. Their physical feasibility is checked independently against the selected sub-bank limits: RA/FA=2R/2W and DA/MA=4R/2W per physical sub-bank. For example, 4R/4W requires at least two RA/FA sub-banks at 2R/2W; 2R/8W can be spread over four sub-banks at 2W each. A logical request cannot bypass a hot sub-bank's limit simply because aggregate RAC slots remain available.

NEX-T029 adds directed tests for both shapes, cross-class demand filling the entire 80R/64W envelope without fixed quotas, a vector/data-heavy region consuming 70R/60W while respecting the selected per-sub-bank limits, and aggregate ceiling enforcement. This is an admission-contract test; it does not change the 80R/64W ceiling or the selected physical port map.


NEX-T029 validation: [CI #47495858479](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/47495858479), commit `7f581c66532ff09ea776a9893cb884f38b039cea`, passed the full simulator workflow (47/47 steps). The directed 4R/4W and 2R/8W request shapes, cross-domain 80R/64W envelope sharing, 70R/60W vector/data-heavy demand, physical sub-bank access accounting and aggregate ceiling checks all passed. Status: **VALID** for the deterministic logical admission contract; selected physical port map and silicon caveats are unchanged.
