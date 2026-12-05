# NEXSUS CPU — Architecture Flow and Progress 001

**Purpose:** One readable overview of instruction delivery, data access, CPU execution, task handoff and System Fabric, with current work order. Detailed specifications remain authoritative for exact contracts.

## 1. System overview

```mermaid
flowchart LR
  subgraph CPU["CPU — native paths"]
    APP["App RAM controller"] --> C0["Code Cache C0"] --> CS["Code Slots CS0–CS7"] --> CST["Code Stream Transfer"] --> EB["Execution Buffer EB"] --> FE["Fetch / Decode / Dispatch"] --> IQ["Class issue queues"] --> EX["Execution units"]
    EX <--> RF["Register banks + RAC"]
    EX <--> CACHE["L1 / L2 / L3 / L4"] <--> DR["Data RAM controller"]
  end
  subgraph FAB["System Fabric — node traffic"]
    NODES["GPU / NPU / FAPU / I/O nodes"] <--> FQ["Fabric routing + destination queues"]
  end
  FQ <--> APP
  FQ <--> DR
  CPUCTRL["CPU task coordinator"] -->|"descriptor: code/data/output addresses"| NODES
  NODES -->|"completion/status notification"| CPUCTRL
```

CPU instruction and data requests use direct/native paths to RAM controllers; they do not pass through System Fabric. GPU and other non-CPU node requests use Fabric. CPU sends task metadata, not code/data/result payload.

## 2. Instruction progress (App RAM → execution)
1. OS/CodeFlow Manager selects a task and logical code page.
2. App RAM controller serves the CPU-native path (64 B/cycle/core; 512 B/cycle for eight cores).
3. Code Cache C0 stages task-aware code; refill is modeled at 16 B/cycle/core.
4. Code Slots CS0–CS7 hold dynamic 2 KiB executable pages.
5. Code Stream Transfer fills the inactive EB bank.
6. Execution Buffer EB supplies one active bank while the other may refill.
7. Fetch/decode/dispatch supplies the backend; issue queues arbitrate eligible operations.
8. Execution units consume register/RAC operands and publish results through register writeback.

Frontend stages overlap. Their serial rates are separate contracts; upstream bandwidth does not remove downstream bottlenecks.

## 3. Data progress (Data RAM ↔ execution)
1. CPU load/store address generation and permission checks identify a Data RAM/cache request.
2. CPU-native Data RAM provides 64 B/cycle/core; eight cores provide 512 B/cycle aggregate.
3. L1/L2/L3/L4 sharing follows fixed 8/4/2/1 instances per eight-core block.
4. LOAD/STORE admission, cache fill, bank arbitration and wide-operation assembly proceed under their own queues and reservations.
5. Loads deliver values through DA/register/RAC paths; stores and transfer operations write through the Data RAM controller.
6. App RAM and Data RAM are separate systems and can progress in parallel.

## 4. System Fabric and node task progress

```mermaid
sequenceDiagram
  participant CPU as CPU task coordinator
  participant RAM as App/Data RAM controllers
  participant FAB as System Fabric
  participant NODE as GPU / other node
  CPU->>NODE: task descriptor (addresses, lengths, permissions, output)
  NODE->>FAB: code/input read requests
  FAB->>RAM: route to correct RAM controller
  RAM-->>FAB: code/input payload
  FAB-->>NODE: deliver payload
  NODE->>FAB: output write request
  FAB->>RAM: route output to Data RAM
  RAM-->>FAB: write completion
  FAB-->>NODE: completion of write
  NODE-->>CPU: task status/completion notification
```

Minimum Fabric service: **128 B/cycle read + 128 B/cycle write concurrently**, independent directional capacities. Multiple nodes must receive service in the same window. The 8×64-bit bank group is only 64 B/cycle; RAM controllers must expose sufficient parallel resources. CPU-native bandwidth is not reduced for Fabric traffic.

## 5. Baselines and validation

| Subsystem | Baseline | Status |
|---|---|---|
| CPU | 8 cores | Fixed comparison baseline |
| CPU-native App/Data RAM | 64 B/cycle/core each | T002/T014 valid at current model scope; physical concurrent service reconciliation open |
| Bank group | 8×64-bit = 64 B/cycle/group | Candidate, not full Fabric capacity |
| Fabric clock | 2× CPU | Clock ratio fixed; lane/protocol open |
| Fabric service | 128 B/cycle read + write simultaneously | T020/T021 VALID on CI #563 (model/service-contract scope) |
| CodeFlow | C0 64 KiB; CS 8×2 KiB; EB 2×2 KiB | T003/T013 valid |
| Cache | 8×L1 / 4×L2 / 2×L3 / 1×L4 | T005 valid; behavior contract draft added; line/assoc/write/coherence/ports remain open |
| Execution | ALU8, Logic8, Compare8, FP64×6, FMA×4, VEC×2, ME512×1 | T006 valid |
| Register | RA/FA/DA 32×64-bit; MA 32×256-bit; G0/G1 16+16; RAC 80R/64W | T024–T026 VALID; NEX-T028 selected per-bank map RA/FA 2R2W, DA/MA 4R2W VALID; T029 shared demand-shaped RAC contract VALID |

## 6. Workstreams and task ownership

| Workstream | Owner role | Deliverable/gate |
|---|---|---|
| Architecture decisions | Architecture coordinator | Decision register + detailed contracts; no active naming conflicts |
| Simulator/model | Implementation engineer | Deterministic service model and instrumentation; no physical-validation claim |
| Tests | Test engineer | Permanent NEX-T ID, invariants, CI wiring and reproducible output |
| Independent review | Audit engineer | Defect log with file/section, severity and reproduction |
| Integration | Integration owner | CPU-native/Fabric concurrency, App/Data independence, fairness and backpressure |
| Benchmark/report | Benchmark owner | Only after foundational path/Fabric tests are VALID; same-commit comparison |

Every task follows: **specification → implementation → independent test → independent audit → correction → full CI → status/report update**. Parallel tasks do not edit the same file without coordinator ownership.

## 7. Ordered plan and current checkpoint

1. **CI/architecture records (P0):** T020/T021 service-contract tests VALID on CI #563; T023 OS/WS timing/protection-epoch model VALID on CI #578; T024 logical 16+16 register-group contract VALID on CI #583. T025 dependency-bearing register trace sweep VALID on CI #594. T026 class-specific RAC port sensitivity VALID on CI #47489260732 (44/44 steps, 143/143 completed rows). T029 demand-shaped shared RAC admission VALID on CI #47495858479 (47/47 steps). Historical T019 results remain retained; its old physical-topology ranking is not a final implementation decision.
2. **NEX-T027 destination-conflict attribution (P0/P1):** implemented dead-result sink semantics and corrected 13-workload replay; CI #47499078054 is pending. The test explicitly checks live-range reuse and that a deliberately duplicated same-cycle destination still stalls. Mark VALID only after full CI passes. Do not treat prior destination-conflict counters as physical writeback demand until this audit closes.
3. **RAM capacity/layout (P1):** 8×64-bit bank group = 64 B/cycle capacity unit. Per-core native App/Data paths require eight group-equivalents per RAM system for the eight-core aggregate (512 B/cycle). Fabric additionally requires 128 B/cycle read + 128 B/cycle write concurrently. Physical port mode, bank placement, independent read/write implementation and per-destination service curves remain OPEN.
4. **Physical register implementation (P1):** selected baseline is 8 sub-banks/class with RA/FA=2R/2W and DA/MA=4R/2W per sub-bank (NEX-T028). T028 validates all 13 canonical traces against this exact map. Physical macro feasibility and production-allocator-quality traces remain follow-up validation.
5. **OS/WS implementation (P2):** T023 model contract is VALID; physical SRAM timing, RAC arbitration implementation, silicon protection behavior, power and clear timing remain OPEN. Continue workspace bank/port implementation and validation without relabeling model assumptions as physical measurements.
6. **Cache behavior (P2):** sharing/capacity topology is fixed and documented; line size, associativity, replacement, write policy, coherence/visibility, ports, MSHRs and refill timing remain OPEN.
7. **System Fabric T012 (P2):** packet/task descriptor, address/permission contract, queues, arbitration/QoS, routing, flow control and end-to-end CPU-native/Fabric concurrency remain OPEN. T020/T021 validate only the deterministic service contract.
8. **Full architecture benchmark (P3):** blocked until P0–P2 foundations above are complete. Then regenerate normalized/native comparisons from one validated revision and publish one consolidated report.

NEX-T028 and NEX-T029 are VALID. NEX-T027 sink/alias attribution is implemented and awaiting CI #47499078054. Do not reopen completed T023–T026 contracts except when a new test demonstrates a concrete regression or missing invariant.
## 8. Status discipline
FIXED is an architecture decision, not silicon validation. VALID means the named test passed on a recorded commit. OPEN means implementation, measurement or protocol is incomplete. T020/T021 are VALID for the tested deterministic service model on CI #563; T022 is VALID on CI #567 for the simulator throughput gate. None of these results claim RTL or physical validation.
