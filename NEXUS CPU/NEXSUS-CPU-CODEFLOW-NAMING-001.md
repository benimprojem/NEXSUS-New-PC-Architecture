# NEXSUS CPU — CodeFlow and Workspace Naming Standard

Status: **canonical names only**. Obsolete identifiers are not retained as aliases in active architecture documentation.

## Naming rule
A singleton has no numeric suffix. Add an index only for multiple independently addressable instances.

## Code path

| Expanded name | Symbol | Responsibility |
|---|---|---|
| CodeFlow Manager | CFM | OS-facing task/page orchestration and safe page lifecycle |
| Code Cache | C0 | 64 KiB task-aware App RAM staging/cache |
| Code Slots | CS0–CS7 | Eight equal, dynamic 2 KiB executable-page slots |
| Code Stream Transfer | CST | Transfer into the inactive execution bank |
| Execution Buffer | EB | CPU-visible code workspace; two 2 KiB banks |
| Code-Flow Continue | CF_NEXT | Manager-only continuation metadata |
| Code-Flow End | CF_END | Manager-only stream-end metadata |

## Workspace names

| Expanded name | Symbol | Capacity | Purpose |
|---|---|---:|---|
| OS Workspace | OW | 8 KiB | OS/kernel working data and control |
| Task Workspace | TW | 8 KiB | Current user/task-local working data |
| Context Pool | CP0–CP3 | 4 × 8 KiB | Protected task context images; pool entries, not task IDs |
| Exception Workspace | XW | 8 KiB | Exception/interrupt entry scratch and handler workspace |

These are separate logical resources with distinct ownership, privilege, lifetime, and save/restore rules.

## Canonical instruction path

```text
App RAM → Code Cache (C0) → Code Slots (CS0–CS7)
        → Code Stream Transfer (CST) → Execution Buffer (EB)
        → Instruction Fetch / Decode / Execute
```

App RAM→C0, C0→CS, and CS→EB are independent queues and may overlap subject to validity, ownership, and backpressure. C0 is staging/cache and is not directly executable. EB is the CPU-visible code buffer, not a register/context image.

## Resource rules
- A single Code Cache is C0; do not add a singleton suffix.
- All eight Code Slots are equal dynamic pool resources; CS0 is not permanently active.
- CP0–CP3 are context-pool positions; task identity is independent of slot residency.
- Active architecture documentation uses only the names in this standard. Historical artifacts do not define current terminology.
