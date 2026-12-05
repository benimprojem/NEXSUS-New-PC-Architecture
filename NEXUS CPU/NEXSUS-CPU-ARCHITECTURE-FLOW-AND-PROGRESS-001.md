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
| Register | RA/FA/DA 32×64-bit; MA 32×256-bit; RAC 80R/64W | T007/T015–T019 valid; physical sub-bank default unselected |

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

## 7. Ordered plan
1. CI and architecture records: CI #563 passed (commit 6cbf0ff); T020/T021 service-contract tests VALID at model scope.
2. RAM capacity: 8×64-bit bank group = 64 B/cycle capacity unit. Per-core native paths require 8 group-equivalents per RAM system for the 8-core aggregate (512 B/cycle); Fabric adds 128 B/cycle read + 128 B/cycle write concurrently. Port-dependent sizing arithmetic is recorded in MEMORY-BANK-TOPOLOGY-001; physical port mode, placement and per-destination service curves remain OPEN.
3. Physical register topology: T019 artifact from CI #563 inspected (32 cases, 24 rounds, 168 ops/case); all completed cases report 142 cycles / IPC 1.183. No default selected. T022 passed full CI #567 (run #47473985189, 41/41 steps); physical topology remains OPEN pending compiler/register-allocator traces and realistic workload sensitivity.
4. Cache/workspace timing and ports: cache behavior draft separates fixed topology from model-only line/latency/LRU/port assumptions; line/associativity, write policy, coherence/visibility, ports/MSHRs remain open. Workspace cycle-model baseline is now recorded in `NEXSUS-CPU-WORKSPACE-TIMING-001.md`; NEX-T023 implementation/CI remains open.
5. System Fabric service contract: T020/T021 VALID in CI #563; physical RAM-controller implementation, visibility/coherence and end-to-end node integration remain open.
6. Full architecture benchmark: only after 1–5; regenerate comparison report from one validated revision.

## 8. Status discipline
FIXED is an architecture decision, not silicon validation. VALID means the named test passed on a recorded commit. OPEN means implementation, measurement or protocol is incomplete. T020/T021 are VALID for the tested deterministic service model on CI #563; T022 is VALID on CI #567 for the simulator throughput gate. None of these results claim RTL or physical validation.
