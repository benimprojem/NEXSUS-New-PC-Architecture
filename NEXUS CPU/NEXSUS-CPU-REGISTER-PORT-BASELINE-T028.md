# NEX-T028 — Selected Register-Port Baseline

**Status:** Architecture baseline selected; model validation pending  
**Decision:** Per physical sub-bank, RA=2R/2W, FA=2R/2W, DA=4R/2W, MA=4R/2W.

## Fixed test conditions

- 8 physical sub-banks per class; 4 per logical group.
- Mapping: `group * 4 + (index_within_group mod 4)`.
- 32 architectural entries/class; G0=0–15 and G1=16–31.
- Global logical RAC budget: 80 read + 64 write slots/cycle, 64-bit slots.
- Same 13 canonical T025 dependency-bearing workload families; no operation/dependency changes.
- 16-wide backend issue model for this controlled trace replay.

## Port allocation

| Class | Read ports/sub-bank | Write ports/sub-bank |
|---|---:|---:|
| RA | 2 | 2 |
| FA | 2 | 2 |
| DA | 4 | 2 |
| MA | 4 | 2 |

DA's read capacity equals the maximum read capacity configured in any class. The selected map keeps DA at 4R and every class at 2W.

## Validation gates

1. Assert the exact class map and eight banks/class.
2. Assert DA read/write capacities obey the maximum-class rule independently by direction.
3. Replay all 13 traces and require every candidate to complete and retire every logical operation.
4. Preserve per-workload cycles, IPC, read/write physical port stalls and destination-conflict counters in the JSON artifact.
5. Do not claim physical SRAM macro feasibility, area, power, timing or production allocator fidelity.

T026 remains an immutable uniform-reference sensitivity experiment. T028 is the new selected-baseline validation; it does not rewrite T026.
