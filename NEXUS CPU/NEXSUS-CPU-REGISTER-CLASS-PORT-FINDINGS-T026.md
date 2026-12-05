# NEX-T026 Register-Class Port Sensitivity Findings

**Status:** VALID — model-only sensitivity evidence  
**Validation:** [CI #47489260732](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/47489260732)  
**Commit:** `ebf200972a4a7ba07204c5b939828039f12d1299`  
**Artifact:** `nexus-cpu-comparison-results`, ID `15919118923`, file `nexus-register-class-ports-t026.json`

## Scope

- 8 physical sub-banks per register class, 4 per logical group; G0/G1 isolation preserved.
- 80R/64W global logical RAC budget; 16-wide issue model.
- 13 dependency-bearing workloads, 11 unique port configurations, 143 result rows.
- Uniform reference: RA/FA/DA/MA all 2R/2W per bank.
- DA read and write ports independently track the maximum configured among RA/FA/DA/MA. Any class increase propagates to DA.
- Deterministic linear-scan trace allocator; not the production compiler allocator.

## Results

All **143/143** candidates completed and retired every logical operation.

| Candidate | Workload effect vs reference | Interpretation |
|---|---|---|
| RA 1R/1W; DA remains 2R/2W | scalar_control 132→251 cycles; 129 read-port stalls | RA cannot be reduced to one read port safely for this trace |
| FA 1R/1W; DA remains 2R/2W | numeric_tile 297→298 cycles; 51 additional read stalls | Small but measurable FP-class sensitivity |
| Any class at 2R/1W | No cycle changes; no physical write-port stalls | No evidence that 2 write ports are needed by these traces solely to avoid write-port stalls |
| RA/FA/MA at 4R/2W | DA is also forced to 4R/2W; numeric_tile 297→296 and mixed VEC+ME512 437→405 | Cannot attribute the improvement to the varied class; DA is simultaneously upgraded |
| DA-only 4R/2W | Same 296/405-cycle results as propagated 4R/2W candidates | Confirms DA upgrade is sufficient to reproduce the measured improvement |

For the mixed VEC+ME512 memory-overlap trace, the uniform reference records 1,195 physical read-port stalls. DA 4R/2W removes these stalls and reduces execution from 437 to 405 cycles (about 7.3%). Numeric-tile improves by one cycle (297→296). Most other workload cycle counts are unchanged.

The reference has 110,566 aggregate destination-conflict stalls across the 13 traces. This is a separate bottleneck from physical read/write port stalls; adding read ports does not resolve it. A dedicated destination/writeback arbitration experiment is required before drawing further port conclusions.

## Decisions and non-decisions

1. Keep 8 physical sub-banks/class and the G0/G1-preserving mapping as the reference topology for the next experiments.
2. Keep 2R/2W as the comparison baseline only; do not label it a frozen physical implementation.
3. Do not select per-class 4R/2W based on this sweep: the DA maximum constraint couples all such candidates.
4. Preserve the DA rule: DA read and write capacities each equal the maximum configured capacity among RA/FA/DA/MA.
5. Investigate destination-conflict/writeback arbitration independently.
6. Do not claim silicon timing, area, power, SRAM macro feasibility, or production-compiler fidelity from these deterministic model results.

## Reproduction

Run the complete `.github/workflows/nexus-cpu-simulator.yml` workflow. The T026 test validates 11 configurations, 13 workloads, 143 rows, full retirement and the per-direction DA maximum constraint.
