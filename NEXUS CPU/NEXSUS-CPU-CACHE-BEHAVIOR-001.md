# NEXSUS CPU — Cache Behavior and Timing Contract 001

**Document ID:** NEXSUS-CPU-CACHE-BEHAVIOR-001  
**Status:** Architecture contract draft; unselected physical cache parameters remain OPEN  
**Scope:** L1–L4 data-cache hierarchy, line handling, replacement, writes, visibility, timing and port service

## 1. Fixed topology and capacity

The following sharing/capacity organization is already the architecture baseline and must not be reopened by cache-policy experiments:

| Level | Instances per 8-core block | Capacity | Sharing |
|---|---:|---:|---|
| L1 | 8 | 1 MiB each | Private per core |
| L2 | 4 | 2 MiB each | One per 2-core group |
| L3 | 2 | 8 MiB each | One per 4-core group |
| L4 | 1 | 64 MiB+ | One per 8-core group |

L1–L4 are Data RAM/cache domains. App RAM instruction delivery uses the separate CodeFlow path (App RAM → C0 → CS → CST → EB); do not merge instruction-fetch C0 behavior into this data-cache policy.

## 2. Existing simulator behavior (not a physical freeze)

The current `nexus_balanced_128` model uses:

| Parameter | Current model value | Status |
|---|---:|---|
| Cache line | 64 B | Simulator assumption; architecture value OPEN |
| L1/L2/L3/L4 hit latency | 2 / 8 / 24 / 64 cycles | Simulator operating point; not measured silicon |
| DRAM miss latency | 120 cycles | Simulator assumption |
| Replacement | Fully associative LRU abstraction | Simplified model; set associativity OPEN |
| Cache ports | One request port, one line/cycle per cache object | Provisional model; physical ports/bandwidth OPEN |
| Wider request service | ceil(bytes / line_bytes) line service | Model rule; bank-level beat/overlap details OPEN |
| Write allocation / write-through policy | Not implemented as a complete policy | OPEN |
| Coherence / invalidation / ownership transfer | Not implemented end-to-end | OPEN |
| ECC, refill queue depth, MSHR count | Not fully specified by this contract | OPEN |

The values above describe the simulator only. They must not be presented as measured NEXSUS hardware performance.

## 3. Required architectural invariants

1. A cache line is the minimum allocation, replacement and coherence unit once the line size is selected.
2. A cache miss may not expose a partially filled line as valid. Refill completion and line-valid publication are atomic.
3. A load may retire only after its required bytes are available and all permission/visibility checks pass.
4. A store must preserve precise architectural ordering and fault behavior. Partial wide stores must follow the memory-access contract; no cache policy may expose a partial architectural write on a validation fault.
5. L1 remains private; L2/L3/L4 sharing follows the fixed groups in §1. A shared line must not be falsely replicated as independent private ownership when the workload uses a shared group.
6. Direct L4-to-active-group distribution is permitted by the existing NEXSUS fill model; L4→L3→L2→L1 cascading is not assumed. The actual distribution path must be measured with transfer timing and queue/port limits.
7. CPU-native RAM service and System Fabric service are independent contracts. Cache fills and evictions consume controller/interconnect resources and must be accounted for without silently deducting the CPU-native 64 B/cycle/core guarantee.
8. Fabric node writes must become visible to CPU readers, and CPU writes must become visible to node readers, under an explicitly defined coherence or software-managed ownership protocol. T020/T021 alone do not prove cache coherence.

## 4. Parameter decisions still required

### 4.1 Line size and associativity
- Compare 32 B, 64 B and 128 B lines using identical logical workloads and explicit capacity normalization.
- Evaluate 4/8/16-way set associativity and fully associative reference behavior.
- Measure conflict misses, capacity misses, tag/data area and refill traffic. No line size or associativity is frozen by the current simulator.

### 4.2 Replacement
- Keep LRU as the reproducible reference policy.
- Compare at least LRU with a low-cost pseudo-LRU policy once set-associative geometry is chosen.
- Replacement state and tie-breaking must be deterministic for repeatable tests.

### 4.3 Write policy
- Define write-back versus write-through, write-allocate versus no-write-allocate, dirty eviction ordering, write-buffer capacity and backpressure.
- Ensure write completion semantics distinguish accepted into cache, globally visible, and durable/controller-complete where applicable.
- Define atomic operation behavior across cache-line and bank boundaries.

### 4.4 Coherence and visibility
- Specify CPU-core coherence for private L1s and shared L2/L3/L4 groups.
- Specify CPU ↔ GPU/Fabric-node visibility, invalidation/ownership transfer, fences, ordering, and completion-before-visible rules.
- Choose hardware-coherent or explicit software-managed clean/invalidate protocol. Until this is defined, cache/Fabric end-to-end integration is OPEN.

### 4.5 Latency, ports and bandwidth
- Define hit latency separately from throughput/port service rate.
- Declare per-level read/write port model, banked service width, request queues, MSHR/refill capacity, hit-under-miss behavior and arbitration.
- Define L4 ingress/egress and direct L4-to-L1 distribution bandwidth; account for destination fanout and multicast/unicast costs.
- Define miss penalty and Data RAM controller service independently from nominal hit latency.

## 5. Validation sequence

1. T005 topology/sharing regression remains VALID for its current model scope.
2. Add deterministic tests for line-size/associativity candidate geometry and replacement invariants.
3. Add write-policy and dirty-eviction ordering tests.
4. Add private-L1/shared-level visibility tests across 2/4/8-core groups.
5. Add CPU/Fabric-node cache visibility and completion-order tests.
6. Add per-level port/MSHR and refill-bandwidth tests.
7. Only after the above are VALID may the full architecture benchmark consume the revised cache model.

## 6. Current status

- **FIXED:** L1/L2/L3/L4 capacities and 1/2/4/8-core sharing groups.
- **MODEL ONLY:** 64-B line, LRU abstraction, 2/8/24/64-cycle cache latencies, 120-cycle DRAM miss, one port per cache object.
- **OPEN:** line size, associativity, replacement implementation, write policy, coherence/visibility, per-level ports/bandwidth, MSHR/refill depth and physical timing.

Related: `NEXSUS-CPU-ARCHITECTURE-DECISION-REGISTER-001.md`, `NEXSUS-CPU-MEMORY-BANK-TOPOLOGY-001.md`, `NEXSUS-CPU-MEMORY-NODE-ACCESS-AND-TASK-DESCRIPTOR-001.md`, and `tools/test_cache_topology_t005.py`.
