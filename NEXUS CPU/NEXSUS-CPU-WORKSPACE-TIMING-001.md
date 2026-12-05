# NEXSUS CPU — OS/WS Workspace Timing and Arbitration 001

**Document ID:** NEXSUS-CPU-WORKSPACE-TIMING-001  
**Status:** Cycle-model baseline selected; SRAM macro timing remains physical-validation OPEN  
**Scope:** OS/WS array service, WLOAD/WSTORE, XFER interaction, RAC arbitration and WS protection-domain reinitialization

## 1. Selected array organization

OS Space (OS) and Work Space (WS) are two physically independent, core-local arrays:

| Property | OS | WS |
|---|---:|---:|
| Capacity | 8 KiB | 8 KiB |
| Banks | 16 | 16 |
| Bank size | 512 B | 512 B |
| Entries per bank | 64 × 64-bit | 64 × 64-bit |
| Per-bank ports | 1 read + 1 write/cycle | 1 read + 1 write/cycle |
| Theoretical array ceiling | 128 B/cycle read + 128 B/cycle write | 128 B/cycle read + 128 B/cycle write |

Mapping within each array:

```
word = floor(byte_offset / 8)
bank = word mod 16
row  = floor(word / 16)
```

The same offset in OS and WS addresses different physical arrays and cannot create cross-workspace bank contention.

## 2. Cycle-model latency baseline

- Workspace bank access latency: **1 cycle** from a granted bank request to read data or write acceptance in the deterministic cycle model.
- Bank throughput: at most one 64-bit read and one 64-bit write per bank per cycle. Latency and throughput are separate parameters; a later SRAM macro may require a different pipeline latency while retaining the same port service.
- Naturally aligned 128/256/512-bit operations touch 2/4/8 consecutive banks. They may complete their workspace-array portion in one modeled service cycle if every bank and the DA/RAC footprint is available.
- A conflict delays only the affected bank/request. Unrelated banks and the other workspace array continue.
- The 1-cycle value is a simulator operating point, not a measured MOSRAM/ASIC timing claim. Replace it only through a recorded test and physical timing evidence.

## 3. RAC admission and WLOAD/WSTORE

RAC is the selected global **80R/64W logical 64-bit slots/core/cycle** pool shared by RA/FA/DA/MA and CPU-originated OS/WS accesses.

- WLOAD reserves workspace read lanes and DA write lanes atomically.
- WSTORE reserves DA read lanes and workspace write lanes atomically.
- Each 64-bit lane consumes one slot; 128/256/512-bit access consumes 2/4/8 lanes on each endpoint.
- RAC admission does not reserve physical bank ports. After logical admission, all required workspace and DA banks must also be serviceable. If any required resource is unavailable, the whole instruction waits; no partial access or architectural commit occurs.
- WLOAD/WSTORE are synchronous architectural operations. They complete only after the full access is serviced and validated.

## 4. XFER and workspace port interaction

XFER.WS.MEM/START uses the transfer engine, not RAC logical slots or DA staging, but it reads the same source workspace array through its bank read ports.

1. XFER may issue at most one 64-bit read beat per source bank per cycle under this baseline; multiple banks may read in parallel.
2. WLOAD and XFER reading the same bank in the same cycle contend for that bank's single read port. Arbitration is age-aware and starvation-resistant.
3. WLOAD/XFER on opposite arrays (OS versus WS) do not share workspace bank ports.
4. The accepted XFER source range is read-reserved for the transfer lifetime. WSTORE overlapping that range waits; writes to unrelated rows/banks may continue if their write ports and RAC slots are available.
5. A same-bank read/write to different rows may proceed through the 1R+1W ports. Same-address read/write is serialized in the baseline; do not rely on unspecified SRAM read-during-write behavior.
6. XFER must make bounded progress; CPU WLOAD must not starve an accepted XFER, and XFER must not indefinitely starve WLOAD. Use age-based arbitration with bounded service quanta.
7. XFER completion is not workspace access completion alone: destination Data RAM/controller service and the transfer token's terminal WAIT rules still apply.

## 5. WS protection-domain reinitialization

WS is not task-ID-owned. It is accessible to PL0 only during an authorized application execution epoch.

**Domain switch sequence:**

1. Revoke the current WS access epoch; reject new PL0 WLOAD/WSTORE and new XFER submissions using that epoch.
2. Drain or cancel already accepted WLOAD/WSTORE/XFER operations. An old-epoch request must not commit after revocation.
3. Release source-range reservations and transfer resources only after the operation reaches a terminal success/cancel/fault state.
4. Clear all 8 KiB of WS before granting the next protection domain access.
5. Publish the new epoch only after the clear is complete and all stale request/token references are invalidated.

**Clear timing baseline:** 16 banks × one 64-bit zero write per bank per cycle × 64 rows = **64 cycles** for an 8 KiB WS clear, assuming the internal clear path can use every bank write port in parallel. This is a deterministic simulator baseline; actual SRAM initialization/clear timing and power must be validated.

A same-domain continuation may preserve WS only when the OS explicitly authorizes it and retains the same security/data domain. Otherwise clear is mandatory.

OS is OS-owned and persists across ordinary application task switches. OS initialization/clear occurs at boot, OS lifecycle boundaries, or explicit recovery—not on every user-task switch.

## 6. Fault and atomicity rules

- Validate privilege, epoch, offset, alignment, complete range, DA selector and transfer token before acceptance.
- WLOAD fault leaves all DA destinations unchanged.
- WSTORE validation fault changes no workspace byte.
- A stale/revoked WS epoch cannot commit any write.
- A runtime XFER failure may physically modify part of the Data RAM destination, but the existing unpublished-destination rule keeps it unusable until full overwrite/recovery.
- Workspace source bytes remain stable against overlapping WSTORE for the lifetime of an accepted XFER.

## 7. Validation gate — NEX-T023

Add a deterministic cycle-level test covering:
- 1-cycle access latency and per-bank 1R+1W service;
- parallel access to distinct banks and independent OS/WS arrays;
- same-bank read/read and write/write contention;
- same-bank read+write to different rows and same-address serialization;
- WLOAD/WSTORE RAC + physical-port atomic admission;
- XFER+WLOAD same-bank contention, opposite-array concurrency and overlapping WSTORE blocking;
- 64-cycle WS clear, old-epoch rejection and no PL0 access before new-epoch publication;
- operation counts, stale-token handling and fairness.

NEX-T023 must pass before workspace timing is used in the full architecture benchmark. The values here validate the deterministic model only, not physical SRAM timing.
