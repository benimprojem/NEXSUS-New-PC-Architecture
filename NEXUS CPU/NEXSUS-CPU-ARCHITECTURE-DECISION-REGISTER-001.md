# NEXSUS CPU — Architecture Decision Register 001

**Document ID:** NEXSUS-CPU-ARCHITECTURE-DECISION-REGISTER-001  
**Date:** 2026-11-16  
**Purpose:** Single checkpoint for approved architecture decisions, preventing routine work from reopening settled topics.

## 1. Authority and status rules

This register consolidates current approved decisions. If an older draft conflicts with this register or a newer explicit user decision, the newer approved decision takes precedence; the older draft must be corrected when next touched.

- **FIXED:** Do not reconsider unless explicitly reopened.
- **BASELINE / PROVISIONAL:** Current selected architecture or simulator setting; tune only through a focused measurement.
- **OPEN:** Not yet decided or verified; may be worked on.

A specification is not proof of physical implementation. Simulator results are not RTL, FPGA, or silicon measurements.

### Anti-regression rules

1. Do not restart design discussions for FIXED items.
2. Use current canonical names, not legacy names from older documents.
3. Distinguish architectural definition from implementation and test completion.
4. A failed test does not silently revoke an approved architecture decision.
5. When a decision changes, update this register and its detailed specification.
6. Keep architecture decisions, simulator parameters, and model results separate.

---

## 2. Core execution resources

| Resource | Per-core configuration | State |
|---|---:|---|
| Arithmetic ALU | 8 | **FIXED** |
| Logic Unit | 8 | **FIXED** |
| Compare Unit | 8 | **FIXED** |
| FP64 execution lanes | 6 | **FIXED** |
| Dedicated FMA units | 4 | **FIXED** |
| Vector execution units (VEC) | 2 | **FIXED for current design** |
| ME512 execution unit | 1 | **FIXED** |
| LOAD execution/admission resources | 8 | **FIXED** |
| STORE execution/admission resources | 4 | **FIXED** |

**Scalar integer execution is split into three independent pools:** Arithmetic ALU=8, Logic=8, Compare=8. Arithmetic ALU handles arithmetic only; Logic handles scalar bitwise/boolean/shift/rotate/bit-mask operations; Compare handles scalar signed/unsigned comparisons. This supersedes the older combined INT=8 lane model; do not add these three pools together as a replacement count for a single shared ALU.

**FP64 + FMA is 6+4.** This is not an open 6/8 FP or 2/4 FMA selection. The latest explicit decision supersedes older generic ISA tables that describe only a minimum of two FP units.

**Issue queues:** independent class queues are required for Arithmetic ALU, Logic, Compare, FP64, FMA, VEC, ME512, LOAD and STORE. Queue depths remain OPEN pending scheduler/ROB and workload analysis. **Global issue width baseline = 16 instructions/cycle.** Compare 8/12/24/32 as controlled sensitivity points; reopen the baseline only with measured evidence. A global issue selector arbitrates dynamically across queues and respects dependencies, operand availability, RAC capacity, physical bank conflicts and writeback conflicts. See `NEXSUS-CPU-ISSUE-WIDTH-RAC-DEMAND-001.md`.

FMA issue throughput and FMA result/dependency latency are separate concepts and must be modeled separately. The latest latency regression attempt is not validated: workflow [43787870423](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/43787870423) failed in regression tests before the latency sweep ran. This does not reopen 6+4.

---

## 3. Architectural register banks

The selected register organization is **32 entries per architectural bank**, with 5-bit selectors.

| Bank | Entries | Entry width | Total capacity | Role |
|---|---:|---:|---:|---|
| RA0–RA31 | 32 | 64 bit | 256 B | Integer, scalar, address |
| FA0–FA31 | 32 | 64 bit | 256 B | Floating point |
| DA0–DA31 | 32 | 64 bit | 256 B | Data staging / transfer |
| MA0–MA31 | 32 | 256 bit | 1 KiB | Vector / matrix operands |

**FIXED rules**
- RB, RC, RD are 32-, 16-, and 8-bit low-bit views of the same RA physical entries; they are not separate banks.
- FP128 uses an even-indexed FA pair.
- ME512 uses an even-indexed MA pair (two 256-bit entries).
- Total RA/FA/DA/MA register payload: 1,792 bytes (1.75 KiB).
- Context header: 64 bytes; complete context image: 1,856 bytes, fitting a 2 KiB resident context slot.
- Register selector width: 5 bits.

**FIXED logical dual-group organization (approved architecture decision)**

Every 32-entry architectural register class is divided into two independently addressable logical groups, without changing its architectural register names, count, selector width or payload:
- Group 0: entries 0–15 (for example RA0–RA15).
- Group 1: entries 16–31 (for example RA16–RA31).
- Apply the same split independently to RA, FA, DA and MA. RB/RC/RD remain bit-width views of the corresponding RA entry; they do not create extra groups or entries.

The two groups have independent logical read/write access paths. The design must permit, in the same cycle, accesses to different registers in opposite groups, including:
- one read from Group 0 while writing a different destination in Group 1;
- one read from Group 1 while writing a different destination in Group 0;
- two writes in one cycle when the destinations are distinct and one is in each group;
- independent reads from the two groups in the same cycle.

This is a logical access/connectivity guarantee, not a claim that the silicon uses exactly two SRAM macros or that each group has only one physical port. Requests within a group, multi-source instructions, FP128 pairs and wide MA/ME512 footprints are still subject to the shared 80R/64W logical RAC budget, instruction-atomic reservation, per-group conflict checks and writeback availability. No two writes may target the same architectural destination in one cycle. Extra same-group ports, replication and banking remain implementation choices and must be measured. The two-group split is FIXED; physical macro count, port count and placement remain OPEN.

**Register connectivity and port-budget analysis (BASELINE / physical verification OPEN)**

Initial worst-case logical operand demand, before broadcast/replication:
- RA: Arithmetic ALU 8×(2R+1W) + Logic 8×(2R+1W) + Compare 8×(2R+1W) = **48 read operands + 24 write results/cycle**.
- FA: FP64 6×(2R+1W) + FMA 4×(3R+1W) = **24 read operands + 10 write results/cycle**. FP128 pair operations consume two 64-bit entries.
- DA: up to **8 load-result writes + 4 store-source reads/cycle**, before transfer/XFER demand.
- MA: VEC=2 and ME512=1; each 256-bit MA entry consumes four logical 64-bit RAC slots per read/write. A 512-bit pair consumes eight slots per source/destination; matrix tile groups scale with their complete MA-entry count.

**RAC logical budget: BASELINE = 80 reads + 64 writes per cycle**, each slot representing one logical 64-bit lane access. This is the selected initial design/simulator point, subject to measured re-evaluation. The shared RAC serves RA/FA/DA/MA and CPU-originated WS/OS WLOAD/WSTORE accesses. It dynamically allocates capacity across ready queues using operand footprints, bank availability and queue age; it is work-conserving and starvation-resistant, with no permanent per-class or per-region quotas. 80R/64W is the maximum aggregate envelope, not a pre-split assignment: one active region may receive 4R/4W, another 2R/8W, or a hot region may borrow capacity left idle by other classes, provided aggregate limits and every physical sub-bank port limit are respected. It atomically reserves every source read and destination write for an instruction, otherwise that instruction does not issue. WLOAD reserves workspace reads plus DA writes; WSTORE reserves DA reads plus workspace writes. A 128/256/512-bit WLOAD/WSTORE consumes 2/4/8 logical 64-bit slots on each side. XFER.WS.MEM/START use the independent transfer engine and do not consume RAC logical slots. Idle capacity in one class is available to another. Pair operations count each physical register entry; each 256-bit MA entry maps to four 64-bit logical RAC slots. Same-destination multiwrite remains prohibited. See `NEXSUS-CPU-RAC-48RW-EVALUATION-001.md`.

**Physical sub-bank organization (selected baseline)**

- Each architectural register class (RA, FA, DA, MA) is divided into **8 physical sub-banks**.
- Each of the two fixed logical groups (G0 and G1) is divided into **4 physical sub-banks**; therefore 8 sub-banks per class and 32 across all four classes.
- Each physical sub-bank holds four entries from its logical group. The baseline deterministic mapping is `physical_subbank = group × 4 + (index_within_group mod 4)`.
- **Selected per-sub-bank port baseline (NEX-T028):** RA = 2R/2W; FA = 2R/2W; DA = 4R/2W; MA = 4R/2W. These are independent physical read/write ports on each of the eight sub-banks in the named class. The DA read count equals the maximum class read count (4R), preserving the DA first-stage staging constraint. This is the selected architecture/model baseline; silicon macro implementation, area, power and timing are not yet validated.
- The global 80R/64W RAC budget remains unchanged and dynamically shared. It is not partitioned into per-bank quotas.
- NEX-T025 (13 workload families, 208 cases, CI #593; explicit 512-bit footprint guard CI #594) established 2R/2W as a feasible uniform reference at 8 banks/class, while the heaviest VEC+ME512 overlap showed read-port pressure. NEX-T026 (11 configurations × 13 workloads = 143 cases, CI #47489260732) measured class sensitivity under the DA maximum rule. Based on that evidence and the explicit architecture decision, NEX-T028 selects the non-uniform per-sub-bank baseline RA=2R/2W, FA=2R/2W, DA=4R/2W, MA=4R/2W. The DA read capacity is 4R, matching the strongest class; all classes retain 2W. T028 validates all 13 dependency-bearing workload families against this exact map. The selection remains a model/architecture baseline, not a silicon macro claim.
- Compare 2/4/8/16 physical sub-banks per register class (1/2/4/8 per logical group) under the same workload traces. Reopen the 8-per-class baseline only if trace replay demonstrates a material, repeatable improvement in throughput or contention.

**Physical organization:** RA, FA, DA and MA remain domain-separated physical register banks. One shared dynamic logical RAC allocator arbitrates their aggregate demand; it does not imply a single monolithic 80R/64W SRAM. Banking, replication, operand collectors/broadcast where proven, bypass and distributed writeback are implementation mechanisms. Multiple independent banks may accept writes in parallel in one cycle, while physical bank conflicts and writeback arbitration are checked separately. Conflicting writes to the same architectural destination are not permitted.

**Queue depths, SRAM macro/replica implementation, cross-unit connectivity, same-group multi-access conflict policy beyond the selected per-sub-bank port baseline, forwarding and writeback arbitration remain implementation/verification OPEN.** The logical starting budget is 80R/64W; the physical realization must be tested against normalized MA footprints and cycle-level contention. Workspace direction remains two independent 8 KiB arrays, each 16 banks × 512 B with 1R+1W per bank.

The older SPM/register note contains conflicting 64-entry figures. Those are superseded by the 2026-11-13 architecture revision and must not be copied forward.

---

### 3.1 Issue queue organization

One independently managed issue queue per execution class: Arithmetic ALU, Logic, Compare, FP64, FMA, VEC, ME512, LOAD and STORE. Each queue feeds the units in its class. Global dispatch/issue selection chooses ready instructions across these queues subject to the global issue limit, dependencies, operand availability, register-port budget and writeback constraints.

Queue depth remains **OPEN**. Global backend issue width is **BASELINE = 16 instructions/cycle**; compare 8/12/24/32 only as controlled sensitivity points. The current simulator front-end/dispatch width remains 8, so sustained throughput is front-end-limited until a separate delivery-width sweep justifies widening it. Do not infer issue width or queue depth from unit count or conflate issue queue capacity with ROB capacity. See `NEXSUS-CPU-ISSUE-WIDTH-RAC-DEMAND-001.md`.

---

## 4. Application instruction path and workspaces

Use the canonical names from NEXSUS-CPU-MEMORY-PATH-AND-NAMING-001. PX, P0–P7, Ping-Pong, SPM0, and L0I are legacy terms, not current architecture vocabulary.

### 4.1 Canonical instruction path

~~~text
Application RAM (App RAM)
  → Code Cache (C0)
  → Code Slots (CS0–CS7)
  → Code Stream Transfer (CST)
  → Execution Buffer (EB)
       ├─ Bank A (2 KiB)
       └─ Bank B (2 KiB)
  → Active Execution Page (selected EB bank)
  → Instruction Fetch / Decode / Execute
~~~

| Resource | Capacity / organization | State |
|---|---:|---|
| Code Cache (C0) | 64 KiB | **BASELINE** |
| Code Slots (CS0–CS7) | 8 × 2 KiB = 16 KiB/core | **FIXED** |
| Execution Buffer (EB) | 2 × 2 KiB = 4 KiB/core | **FIXED** |
| Active Execution Page | One active 2 KiB EB bank | **FIXED role** |
| OS workspace (OS) | 8 KiB | **FIXED** |
| Work Space (WS) | 8 KiB | **FIXED; not task-ID-owned** |
| Context Pool (CP0–CP3) | 4 × 8 KiB; 16 × 2 KiB context slots/core | **FIXED** |
| Exception Workspace (XW) | 8 KiB; 8 × 1 KiB slices | **FIXED** |

Code Slots are equal pool resources, not permanently assigned to tasks. CST fills only the inactive EB bank; switching occurs only when the destination bank is ready and validated. Code residency and task-context residency are independent.

### 4.2 Current frontend simulator operating point

| Stage / resource | Current model setting |
|---|---:|
| App RAM instruction path | 64 B/cycle/core; 512 B/cycle for 8 cores |
| App RAM→C0 refill stage | 16 B/cycle |
| C0→CS | 20 B/cycle |
| CS→EB | 20 B/cycle |
| EB consume | 16 B/cycle |
| Frontend queue depth | 2 |

These are simulator operating points, not fixed silicon timing or final RTL parameters. New documentation must use canonical names.

---

## 5. Memory architecture

### 5.1 Separate memory paths

**FIXED**
- Each CPU core has its own independent 64 B/cycle App RAM instruction-fetch connection.
- Eight cores can fetch concurrently: 8 × 64 B/cycle = 512 B/cycle aggregate App RAM connection capacity.
- System Fabric coordinates the eight core-facing App RAM paths; do not model them as one shared 64 B/cycle bus or one global per-core queue.
- App RAM bank scheduling and outstanding-request capacity are modeled per core connection; same-core requests may contend locally.
- **Model boundary:** the simulator's eight-bank/per-core scheduling is an abstraction for local contention tests, not a frozen physical App RAM bank count, bank layout, or port implementation. Physical App RAM organization and the detailed System Fabric arbitration/fairness policy remain **OPEN**.
- App RAM and Data RAM are separate memory systems with independent controllers and paths; they may progress concurrently.
- Each CPU core has its own independent 64 B/cycle Data RAM connection. Eight cores therefore provide 8 × 64 B/cycle = 512 B/cycle aggregate Data RAM connection capacity.
- Data RAM core-facing paths must not be modeled as one shared 64 B/cycle bus or one global per-core queue. System Fabric coordinates the independent paths.
- App RAM is the instruction source. Data RAM stores mutable data, task state, and protected OS/context backing.
- Data RAM is not an instruction-fetch source.
- App RAM and Data RAM must not be collapsed into one global controller or queue.
- App RAM and Data RAM are attached to the shared System Fabric memory architecture; memory is a fabric resource, not a private memory island owned by one CPU. The Fabric may serve multiple CPU/system clients, with arbitration and QoS across requesters.
- The minimum bank-group organization for both App RAM and Data RAM is **8 banks × 64 bit per bank = 512 bit (64 B) aggregate group width**. This is eight 64-bit banks, not 64 banks. A 512-bit aligned stripe spans all eight banks.
- The eight-core CPU block retains eight independent 64 B/cycle core-facing connections per memory system (512 B/cycle aggregate connection capacity). The physical number of bank groups and how the Fabric provisions enough aggregate service across multiple CPU/system clients remain OPEN; do not infer one group per core or a total of only eight banks.
- Bank mapping/hash, physical port implementation, group replication/placement, and Fabric arbitration/fairness/QoS remain OPEN for measurement and design.

### 5.2 Data RAM bandwidth and bank group

| Parameter | Current architecture baseline | State |
|---|---:|---|
| Per-core Data RAM connection | 64 B/cycle/core | **FIXED** |
| Eight-core aggregate connection capacity | 512 B/cycle | **FIXED** |
| Banks per bank group (App RAM and Data RAM) | 8 | **BASELINE** |
| Local bank slice | 64 bit (8 B) | **BASELINE** |
| Aggregate group width | 512 bit (64 B) = 64 B/cycle per group | **BASELINE** |
| Interleave granule | 8 B | **BASELINE** |
| 512-bit aligned transfer | One 64-byte stripe across 8 banks | **BASELINE** |

Eight banks × 64 bit is the minimum bank-group baseline for both App RAM and Data RAM. It is not a claim that the whole fabric-connected memory system contains only eight banks. The motherboard concept diagram (`Anakart_temsili_tasarim.jpg`) shows Data MOSRAM resources distributed around the System Fabric, consistent with fabric-attached shared memory rather than a CPU-private bank island. The total number and placement of bank groups across the fabric remain OPEN; do not assume 8 groups per core. Folded bank selection is only a simulator candidate; final physical address mapping remains open to validation.

### 5.3 Already specified memory behavior

These are existing specifications, not new design tasks:
- LOAD/STORE and indexed/update forms.
- Effective-address calculation, bounds, natural alignment, ownership and permission validation.
- All-checks-before-commit behavior for protected memory operations.
- ATOM access rights and atomic-operation validation.
- Multi-bank wide-access tracking and all-or-none request admission.
- Per-bank queues, local arbitration, read/write turnaround, and wide-access completion.
- Independent App RAM and Data RAM controller progress.
- Private task data, explicit shared ranges, protected OS/context memory, and PL0/PL1/PL2 access policy.

Implementation-specific tests remain required; these behaviors must not be redesigned from scratch.

### 5.4 Cache hierarchy

The following capacities are **FIXED by the latest explicit architecture decision**:

| Cache level | Capacity | Sharing scope | State |
|---|---:|---|---|
| L1 | 1 MiB | Private to each core | **FIXED** |
| L2 | 2 MiB | Shared by each pair of cores | **FIXED** |
| L3 | 8 MiB | Shared by each group of four cores | **FIXED** |
| L4 | 64 MiB or more | Shared by each group of eight cores; not shared with the next group | **FIXED** |

The simulator contains and tests this grouping: L1 private, L2 per 2-core group, L3 per 4-core group, and L4 per 8-core group. These sharing scopes and capacities are both fixed decisions; do not reopen them during routine work.

**FIXED working-set placement rule — select the home level by the number of collaborating cores:**

| Collaborating cores | Working-set home | Role |
|---|---|---|
| 1 | L1 | Private execution working set |
| 2 | L2 | Pair-shared working set |
| 3–4 | L3 | Four-core shared working set |
| 5–8 | L4 | Eight-core shared working set |
| More than 8 | One L4 home per eight-core group | Cross-group sharing is not implied; it requires explicit inter-group transfer/visibility rules |

The selected level is the natural preparation/residency point for that collaboration scope. All participating cores read and share data from that common cache object. Lower levels may be populated naturally by demand accesses and the eventual fill policy; the simulator must not fake a group-shared working set by copying it into every private L1. Untimed prefill is a measurement setup operation, not a claim that real hardware loads data at zero cost.

**Within one eight-core block, both four-core L3 groups access the same L4.** An L4-resident line can therefore be served to cores on either side of the L3-group boundary; separate L3/L2 groups do not imply separate L4 homes. The isolation boundary is between eight-core L4 blocks, not between their internal L3 groups. The canonical instance count per eight-core block is **8×L1 / 4×L2 / 2×L3 / 1×L4**.

**FIXED cache instance topology per eight-core block:**

```text
Core 0–7: 8 × private L1 (1 MiB each)
Core pairs: 4 × shared L2 (2 MiB each)
Four-core groups: 2 × shared L3 (8 MiB each)
Eight-core block: 1 × shared L4 (64 MiB+)
```

Every core can address its own L1, its pair's L2, its four-core group's L3, and the common eight-core L4 according to access/visibility rules. Both L3 groups inside one eight-core block can access the same L4; an L3-group boundary is **not** an L4 isolation boundary. Only the boundary between distinct eight-core L4 blocks separates L4 homes; cross-block visibility/transfer requires an explicit mechanism.

This topology describes cache **instances and sharing**, not request ports or bandwidth. The numbers 8/4/2/1 must not be interpreted as port counts. Port count, per-level service bandwidth, arbitration, and contention remain configurable/open; the simulator's earlier one-request-per-cycle shared-port setting is only a provisional experiment, not an approved architectural decision.

**FIXED multi-block data distribution principle:** For workloads spanning more than eight cores, data may be staged directly from Data RAM/main memory into the L4 homes of the participating eight-core blocks. Shared-data distribution is sourced from memory directly to the selected L4 homes; it does not require one L4 block to forward data through another L4 block. Each block then serves its own cores through its local L3/L2/L1 hierarchy.

Supported architectural distribution choices:
- **Partitioned:** disjoint data chunks are assigned to individual L4 blocks; each block receives its chunk directly from memory.
- **Replicated/shared read-mostly:** the same read-only or explicitly shared data range is delivered directly from memory to each selected L4 home.
- **Selective multicast:** only the chosen subset of L4 homes receives a shared range directly from memory.

This establishes the data-source and route principle, not yet the transfer protocol. Address-range ownership, destination selection, chunk size/alignment, scheduling, bandwidth reservation, write/update visibility, and completion/fault handling remain OPEN. Writable replicas must not be assumed coherent; an explicit ownership/update protocol is required before concurrent writes are permitted.

**OPEN:** cache-line size, associativity, replacement, hit/miss latency, bandwidth/ports, write policy, inclusion/exclusion, coherence/visibility protocol, cross-group transfer, and interaction with the L1–L4 logical memory-domain/zone model. A logical access domain is not automatically the same thing as a physical cache instance.

---

## 6. Protection, task state, and exceptions

**FIXED / specified baseline**
- Privilege levels: PL0 user task, PL1 supervisor/OS, PL2 machine/firmware.
- App RAM contains executable command streams; Data RAM contains mutable data and protected task/OS context backing.
- Task-private memory is isolated by default; sharing requires explicit grants.
- User code follows write/execute separation by default.
- Context payload uses existing RA/FA/DA/MA banks; no additional architectural register bank is introduced for context save.
- ECS holds hardware exception/return metadata.
- XW provides depth-selected exception-entry workspace.
- Persistent privileged exception frames and full task contexts reside in protected Data RAM.
- CP0–CP3 provide the current per-core resident context pool: 16 × 2 KiB slots/core, with spill to protected Data RAM.
- Workspaces are core-local and are not automatically coherent or migrated between cores. WS is not task-owned; application data that must survive migration is explicitly exported to protected Data RAM and restored through CPU-mediated LOAD→DA→WSTORE.

Detailed numeric CSR encodings, optional counters, exact permission-cache/translation implementation, and some IRQ controller encodings remain open where the detailed specifications say so.

---

## 7. Instruction encoding and data representation

| Rule | Decision | State |
|---|---|---|
| Base instruction word | 64 bit | **BASELINE** |
| Memory byte order | Little-endian | **FIXED** |
| Register selector | 5 bit | **FIXED** |
| Address width | 64 bit | **FIXED baseline** |
| Maximum CPU data operation | 512 bit | **BASELINE** |
| Supported memory access widths | 8/16/32/64/128/256/512 bit | **BASELINE** |

The instruction encoding document remains a draft wherever it explicitly marks format details, reserved encodings, or opcode assignments as unfrozen. Do not describe the entire ISA encoding as frozen.

---

## 8. System Fabric relationship

**FIXED architectural direction**
- System Fabric is the system-level communication and transfer infrastructure; CPU is not the mandatory transit point for all node-to-node transfers.
- CPU has direct/native App RAM and Data RAM access paths. CPU-native requests do not traverse System Fabric.
- System Fabric must provide at least **128 B/cycle read + 128 B/cycle write concurrently** as separate directional capacities.
- Fabric must distribute simultaneous requests across multiple nodes. CPU-native App/Data bandwidth remains independently available and is not borrowed or reduced to satisfy Fabric traffic.
- The 8×64-bit bank-group candidate is 64 B/cycle and cannot alone satisfy the 128 B/cycle Fabric minimum; RAM controllers require sufficient independent groups/ports/replication or an equivalent topology.
- CPU, GPU, FAPU, NPU, MOSRAM, M-SSD, and I/O are independent nodes connected through the Fabric.
- Node clocks, Fabric clock, and memory clocks are independent domains.
- Dynamic routing, arbitration, traffic scheduling, flow control, QoS, and direct node-to-node transfer are part of the Fabric design direction.

**FIXED clock relationship:** System Fabric runs at **2× the CPU core clock** for the current NEXSUS CPU baseline. One CPU cycle therefore contains two Fabric scheduling ticks. The Fabric uses these faster ticks to time-interleave requests, independently schedule destination queues, and keep eligible output paths continuously occupied. Different destinations may receive transfers in the same CPU-cycle window, creating an effectively simultaneous view without requiring every physical write to occur at the exact same instant.\n\n**OPEN:** final physical lane count beyond the minimum service contract, lane allocation granularity, routing topology, protocol/packet details, destination queue depths, arbitration/QoS policy, and silicon-level latency/throughput. The 2× clock ratio improves scheduling opportunity; it does not by itself double a link's byte bandwidth. Link width, port count, destination service rate, and contention still bound throughput.

---

## 9. Simulator and comparison rules

1. Use the same logical workload and operation counts for every compared architecture/topology.
2. Keep architecture configuration separate from simulator tuning parameters.
3. Report throughput, dependency latency, memory stalls, and total cycles separately.
4. A model result validates only the modeled behavior and assumptions.
5. Never describe simulator results as measured CPU performance.
6. Do not change INT=8 / FP64=6 / FMA=4 / VEC=2 / ME512=1 merely to improve one benchmark result.

The 8-core comparison configuration is an established test configuration. It does not, by itself, freeze every future product to exactly eight cores.

---

## 10. Remaining work — current ordered plan

Completed items are not reopened unless a new test or explicit design change requires it.

### 1. CI and architecture records
- [x] NEX-T019 sensitivity sweep passed on CI run [45490853958](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/45490853958).
- [x] Record NEX-T019 as VALID within its synthetic topology-sensitivity scope and preserve the run link.
- [x] NEX-T022 physical-port throughput gate passed full CI #567 (run [47473985189](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/47473985189), 41/41 steps); topology selection remains OPEN.
- [x] Preserve and inspect the dedicated T019 JSON artifact from CI #563 (artifact ID `15807817615`); 32 cases, 24 rounds, 168 ops/case. No topology is ranked because all completed cases report 142 cycles / IPC 1.183.
- [x] Refresh this register, Test Registry, memory-path naming reference and workspace naming reference with the verified artifact and canonical OS/WS symbols.
- [ ] Add compiler/register-allocator-derived traces and a throughput-sensitive mixed workload; T022 passed, but T019 still does not rank topologies and no physical default is selected.

### 2. RAM service contract — CPU-native plus Fabric clients
- [x] CPU has direct/native App RAM and Data RAM paths; CPU requests do not traverse System Fabric.
- [x] GPU/other non-CPU nodes request code/data through System Fabric to the RAM controller; CPU is not the payload relay.
- [x] RAM may service CPU-native and Fabric-originated traffic concurrently, with local bank/port conflicts and fair arbitration only where resources are actually shared.
- [x] Establish minimum Fabric service of 128 B/cycle read + 128 B/cycle write concurrently, with multi-node distribution and fairness tests (NEX-T021, CI #563; model/service-contract scope).
- [x] Validate concurrent CPU-native App/Data RAM access and Fabric-originated RAM service without CPU payload relay (NEX-T020, CI #563; model/service-contract scope).
- [x] Define group-equivalent capacity arithmetic in `NEXSUS-CPU-MEMORY-BANK-TOPOLOGY-001.md`: each 8×64-bit group = 64 B/cycle; eight-core CPU-native path = 512 B/cycle per App/Data system; Fabric minimum is additional 128R+128W concurrently. Port-dependent sizing is explicitly conditional, not a fixed physical count.
- [ ] Integrate destination queues/QoS, shared-bank arbitration, physical controller service curves and validate the actual simultaneous-load envelope.
- [ ] Freeze task descriptor/header, address-domain permissions, cache visibility/order, result writeback and end-to-end completion protocol.

### 3. Register physical topology
- [x] NEX-T019 tested 32 configurations (2/4/8/16 sub-banks × four per-bank port candidates × distributed/concentrated patterns); no default topology selected.
- [x] Inspect and preserve the dedicated sweep JSON artifact (CI #563, artifact ID `15807817615`).
- [x] Add deterministic dependency-bearing workload traces across 13 canonical families, including ME512 and mixed VEC+ME512 memory overlap (NEX-T025, CI #593; test allocator, not production allocator).
- [x] Compare 2/4/8/16 banks/class and 1R/1W, 2R/1W, 2R/2W, 4R/2W under fixed 80R/64W RAC; model evidence supports 8-bank 2R/2W as the minimum viable baseline, while the mixed ME512 trace needs stronger read service (8-bank 4R/2W or 16-bank 2R/1W both reach 405 cycles).
- [ ] Decide between 8-bank 4R/2W and 16-bank 2R/1W for heavy mixed workloads; quantify physical macro/port area, timing, power and writeback/operand-collector cost. Physical ports remain OPEN.

### 4. Cache and workspace timing/ports
- [x] Cache sharing/capacity groups are defined and tested by T005.
- [x] Added `NEXSUS-CPU-CACHE-BEHAVIOR-001.md` to separate fixed topology from simulator-only values and enumerate required policy/visibility tests.
- [ ] Decide line size, associativity, replacement, write policy, coherence/visibility, per-level ports/bandwidth, MSHR/refill depth and physical timing; current 64-B/LRU/latency values remain simulator assumptions.
- [x] Select the workspace cycle-model baseline in `NEXSUS-CPU-WORKSPACE-TIMING-001.md`: separate 16×512 B OS/WS arrays, 1R+1W per bank, 1-cycle access, 80R/64W RAC, 64-cycle WS clear; explicit XFER/WLOAD/WSTORE interaction and epoch revoke/drain/clear/publish sequence.
- [x] Implement and validate NEX-T023; CI #578 is VALID for the cycle-model/protection-epoch contract. SRAM macro latency, clear timing/power and physical transfer throughput remain OPEN.
- [x] Resolve canonical symbol in the current workspace and memory-path naming references: OS Space = OS, Work Space = WS.
- [ ] Audit older context/interface documents and update active prose; retain legacy labels only in clearly marked historical migration notes.

### 5. System Fabric integration
- [ ] Define packet/task descriptor, source/destination addressing, permissions, queue depths, arbitration/QoS, routing and flow control.
- [ ] Integrate 2× CPU clock scheduling ticks with physical link width and destination service rate; do not infer 2× bandwidth from clock ratio.
- [ ] Test CPU direct RAM progress alongside Fabric node requests, GPU code/data fetch, result writeback, completion notification, fairness and backpressure.

### 6. Full architecture benchmark and comparison
- [ ] After steps 1–5, rerun the manual full architecture benchmark with updated RAM/Fabric/cache/workspace models.
- [ ] Rebuild normalized and native comparison reports; retain identical logical work and clearly state simulator-only assumptions.
- [ ] Audit all generated artifacts and publish one consolidated report.

## 11. Conflict resolution and change log

- The 2026-11-17 explicit clarification establishes independent Data RAM connections of 64 B/cycle per core (512 B/cycle aggregate for eight cores); the older 64 B/cycle aggregate wording is superseded. The 2026-11-13 revision also confirms 32-entry RA/FA/DA/MA banks.
- The 2026-11-16 App RAM connection correction establishes 64 B/cycle per core and 512 B/cycle aggregate for the eight-core block; System Fabric coordinates independent core-facing paths. Older 64-entry register tables are superseded.
- The 2026-11-24 workspace naming decision establishes **OS** and **WS** as the only current workspace symbols. Superseded workspace symbols must not appear in current architecture text. PX, P0–P7, Ping-Pong, SPM0, and L0I remain legacy terms.
- The latest explicit execution-resource decision fixes INT=8, FP64=6, FMA=4, VEC=2, ME512=1.
- Cache sharing is already defined and simulator-tested: private L1, L2 shared per 2 cores, L3 per 4 cores, and L4 per 8-core group. The latest explicit capacity decision fixes these to L1=1 MiB/core, L2=2 MiB/2-core group, L3=8 MiB/4-core group, and L4=64 MiB+/8-core group.

- 2026-11-24: replaced the former shared INT=8 execution pool with three independent fixed pools: Arithmetic ALU=8, Logic=8, Compare=8. Added class-specific issue queues; queue depths and physical register ports remain open pending aggregate demand analysis. Affected files: ISA-001 and this decision register.

When a decision changes, append the date, old value, new value, reason, approving instruction, and affected specification/test files. Never silently overwrite history.


### 2026-12-05 — Logical dual-group register access

- Previous wording: 32-entry RA/FA/DA/MA banks were documented without their approved logical 16+16 access partition.
- Approved wording: each class has independent logical Group 0 (0–15) and Group 1 (16–31), each with separate read/write access paths; distinct cross-group simultaneous read/write and dual-write are required.
- Reason: permit concurrent operand reads and independent destination writeback without forcing all traffic through one undivided logical bank.
- Scope boundary: this does not change 32 architectural entries, register widths, or global RAC 80R/64W; exact physical SRAM/macros/ports remain open.
- Affected files: this decision register, NEXSUS-CPU-REGISTER-TRACE-001.md, legacy register-view note, and NEX-T024 tests.


### 2026-12-05 — Dependency-bearing physical register trace sweep (NEX-T025)

- Validation: CI #593 passed the complete simulator workflow (43/43 steps); the 13-workload, 208-candidate register trace sweep and 32-case sub-bank sensitivity sweep both passed. Artifact `nexus-cpu-comparison-results` ID `15917719377` preserves the JSON results.
- Retained reference: 8 physical sub-banks per register class / 4 per logical group. The model supports 2R/2W per bank as the minimum viable mixed-workload baseline; this is not a physical port freeze.
- New finding: the mixed VEC+ME512 memory-overlap trace has 1195 read-port stalls at 8-bank 2R/2W (437 cycles). Both 8-bank 4R/2W and 16-bank 2R/1W reach 405 cycles without read-port stalls. The two alternatives remain OPEN pending physical cost and per-class port analysis.
- The separate sub-bank sweep's 142-cycle completion floor prevents cycle-based topology ranking; conflict counters and feasibility are the valid observations. Concentrated destination conflicts remain even with more banks.
- Scope: deterministic model validation only; no production compiler allocator fidelity or silicon timing/area/power claim.


### 2026-12-05 — Register-class port sensitivity (NEX-T026)

- Validation: [CI #47489260732](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/47489260732) passed the full workflow (44/44 steps); artifact ID `15919118923` preserves 143 T026 result rows.
- All 143 candidates completed and retired all logical operations. RA 1R/1W caused scalar-control to rise from 132 to 251 cycles; FA 1R/1W caused a smaller numeric-tile regression (297 to 298 cycles). 2R/1W showed no cycle change and no physical write-port stalls were observed.
- The DA maximum-capacity rule couples the 4R/2W variants: increasing RA, FA or MA also increases DA. Those candidates match the DA-only 4R/2W point, improving mixed VEC+ME512 from 437 to 405 cycles and removing 1195 read-port stalls. This is evidence for the DA staging path, not proof that each varied class independently requires 4R/2W.
- The uniform reference retains 110,566 aggregate destination-conflict stalls; writeback/destination arbitration remains a separate open item.
- Decision: retain 8 sub-banks/class and 2R/2W as comparison reference only. **No physical register-port defaults are frozen by T026.** Continue with destination-conflict/writeback arbitration and a decoupled DA/class-specific study.
- Scope: deterministic model validation only; no silicon timing, area, power or production allocator fidelity claim.
- Affected files: TEST-REGISTRY-001.md, NEXSUS-CPU-REGISTER-TRACE-001.md, this decision register, and NEXSUS-CPU-REGISTER-CLASS-PORT-FINDINGS-T026.md.


### 2026-12-05 — NEX-T027 next-task gate: destination-conflict attribution

- T026 reports 110,566 aggregate destination-conflict stalls in the uniform reference across 13 traces. These counters are not yet accepted as physical writeback demand.
- Code audit found that the T025 deterministic linear-scan allocator releases a result immediately when it has no later consumer. Independent throughput traces can therefore reuse the same architectural destination for many consecutive dead results, even while the scheduler may attempt to issue them together.
- Required next step: instrument and test allocator/writeback overlap semantics, separate dead-result sink behavior from architecturally committed destinations, and quantify same-cycle destination aliasing before changing writeback hardware assumptions.
- No architecture port decision is changed by this audit. T026 remains VALID within its declared model-only scope; destination-conflict interpretation is OPEN pending T027.


### 2026-12-05 — Demand-shaped shared RAC allocation

- Clarification: 80R/64W remains the maximum aggregate logical service envelope per core per cycle, not a fixed per-class/per-region reservation. Ready instructions receive atomic grants from the shared pool; idle capacity is borrowable without fixed quotas.
- Valid request shapes include 4R/4W and 2R/8W. These are logical RAC grants, not per-sub-bank port promises; physical feasibility still obeys RA/FA=2R/2W and DA/MA=4R/2W on each selected physical sub-bank.
- Reason: avoid idle RAC capacity in one register domain while another domain is blocked by an artificial quota. Preserve independent global read/write ceilings and physical bank contention.
- Validation: [CI #47495858479](https://github.com/benimprojem/NEXSUS-New-PC-Architecture/actions/runs/47495858479), commit `7f581c66532ff09ea776a9893cb884f38b039cea`; full simulator workflow passed 47/47 steps. Directed demand shapes, cross-domain full-envelope allocation, physical sub-bank access accounting and aggregate ceiling assertions passed.
- Affected files: `NEXUS CPU/tools/rac_allocator.py`, `NEXUS CPU/tools/test_rac_flexible_budget_t029.py`, register trace specification, test registry and simulator workflow.
