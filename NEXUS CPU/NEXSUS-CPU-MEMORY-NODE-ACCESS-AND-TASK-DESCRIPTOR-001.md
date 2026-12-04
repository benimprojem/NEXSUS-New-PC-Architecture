# NEXSUS CPU — Shared RAM Node Access and Task Handoff

**Document ID:** NEXSUS-CPU-MEMORY-NODE-ACCESS-AND-TASK-DESCRIPTOR-001  
**Status:** Architectural direction accepted; protocol details OPEN  
**Scope:** CPU-native RAM access, System Fabric node access, shared code/data residency, task descriptor and completion flow

## 1. Core principle

RAM is a shared service endpoint. The CPU is the task coordinator, but it is not a mandatory relay for memory traffic between RAM and other processing nodes.

A CPU task may launch work on a GPU or another node. The task's code and data remain in RAM at declared locations. The target node requests them through System Fabric and the RAM controller. While that happens, the CPU continues its own native RAM work independently, subject only to actual shared-resource conflicts.

## 2. Access paths

### CPU-native path

- CPU instruction fetch accesses App RAM through its native CodeFlow path.
- CPU data/context access reaches Data RAM through the native CPU memory path.
- These native CPU paths do **not** traverse System Fabric.
- The existing CPU-facing baseline remains 64 B/cycle/core for App RAM and 64 B/cycle/core for Data RAM. For eight cores, each system has 512 B/cycle aggregate CPU-facing capacity.

### Fabric node path

- GPU, FAPU, NPU or another non-CPU node issues a memory request through System Fabric.
- Fabric routes the request to the appropriate App RAM or Data RAM controller.
- RAM/controller returns requested code/data to the requesting node through Fabric.
- A node's request does not require CPU registers, CPU workspace, or CPU software to forward the payload.

App RAM and Data RAM are independent controllers/service domains. Both may concurrently serve their CPU-native and Fabric-originated clients.

## 3. Concurrency and capacity

The architecture requires concurrent service, not a particular bank-group diagram.

- CPU-native and Fabric-originated requests must be independently accepted and scheduled.
- CPU-native bandwidth is not silently reduced by Fabric traffic, and Fabric capacity is not assumed to be free or unlimited.
- Physical banks, ports, queues, controller pipelines, refresh/ECC and power limits may create local contention.
- A conflict may backpressure the affected request or bank. It must not globally stop unrelated CPU requests or independent App/Data service.
- Fairness/QoS must prevent starvation under sustained mixed traffic.
- Fabric-side service capacity is specified separately from CPU-native 64 B/cycle/core. The minimum is **128 B/cycle read and 128 B/cycle write concurrently**, with reads/writes distributable across multiple nodes. Total RAM/controller capacity must cover the chosen simultaneous-load envelope; CPU-native capacity is not reduced to make room for Fabric traffic.
- Bank-group count, placement, interleaving and replication are implementation choices. Tests validate service rates and concurrency, not one fixed group layout.

## 4. Task descriptor/header

The CPU submits a descriptor to the target node/engine. The descriptor must identify:

| Field | Purpose |
|---|---|
| Task ID + generation | Distinguish task instances and reject stale completion |
| Target node/engine | GPU or other execution destination |
| Code address + length | Executable region in App RAM or approved code memory |
| Input address + length | Input payload in shared RAM |
| Output address + capacity | Where the target writes result data |
| Memory-domain/address-space IDs | Define translation and ownership |
| Permission/capability token | Bound read/write/execute access |
| Completion destination | Queue, event, interrupt or other notification target |
| Status/flags | Cancellation, error handling and optional dependencies |

Exact bit layout, descriptor alignment, versioning and ABI are not frozen by this document.

## 5. Task lifecycle

1. CPU prepares code/data in RAM and validates the descriptor's ranges and permissions.
2. CPU publishes the descriptor to the target's submission queue and performs the required memory-ordering operation.
3. Target node fetches code and reads input through System Fabric/RAM controllers; CPU remains free to execute its own workload.
4. Target node writes output directly to the declared RAM destination, within descriptor bounds.
5. Target publishes status and signals completion to the declared destination.
6. CPU handles completion, checks status/result metadata, and consumes the result if needed. The result payload need not be copied through CPU registers or workspace.

## 6. Required correctness and protection rules

- Code, input and output ranges must be validated for overflow, bounds, address domain and permissions.
- A task cannot write outside its declared output region.
- Descriptor/task generation prevents stale or duplicate completion from being mistaken for the current task.
- Completion must be ordered after all target writes become visible under the selected memory model.
- Cancellation, target fault, timeout and partial output need explicit status semantics.
- Cache coherence or explicit clean/invalidate/ownership transfer must ensure CPU and node observe correct code/data.
- CPU task launch must not imply that CPU copies the entire code or data payload to the node.

## 7. Minimum Fabric service envelope

The first integration operating point requires at least 128 B/cycle of aggregate System Fabric read service and 128 B/cycle of aggregate write service concurrently. Read and write capacities are independent. A Fabric read may be routed to one or more target nodes while a write from another node is accepted in the same cycle. This is a Fabric-wide minimum across RAM destinations, not 128 B/cycle per RAM controller. The implementation must sustain this service while CPU-native App RAM and Data RAM requests continue on their direct paths.

An 8×64-bit physical bank group is only a 64 B/cycle candidate. It is not sufficient alone for the minimum Fabric service rate; controller topology must expose the required directional capacity through parallel groups, ports, replication or another validated design.

## 8. Open protocol decisions

Before full Fabric integration, define:

- Fabric-side bandwidth and destination service curves.
- Request/response packet format, queue depths and arbitration/QoS.
- Task descriptor binary encoding and submission mechanism.
- Address translation, memory-domain IDs, IOMMU/protection and capability model.
- Cache coherence, visibility, fences and memory ordering.
- Completion queue/event/interrupt protocol and exactly-once semantics.
- Fault, cancellation, timeout and recovery behavior.

## 9. Validation plan

Proposed test: **NEX-T020 — Concurrent CPU-native and System Fabric RAM service**.

The test must show CPU-native App/Data RAM traffic progressing while a GPU-like Fabric client fetches code/input and writes output; CPU must not relay the payload. It must also verify independent App/Data progress, local bank conflicts, fair service, backpressure, permission faults and completion ordering.

This is an architectural service contract and simulation plan. It does not claim physical MOSRAM timing, area, power or silicon validation.
