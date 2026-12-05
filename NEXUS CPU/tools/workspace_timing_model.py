"""Deterministic cycle model for NEXSUS OS/WS workspace service (NEX-T023)."""
from dataclasses import dataclass

OS = "OS"
WS = "WS"
SIZE_BYTES = 8192
BANKS = 16
BANK_BYTES = 512
WORDS_PER_BANK = 64
ACCESS_LATENCY = 1
RAC_READS = 80
RAC_WRITES = 64


class WorkspaceFault(ValueError):
    pass


@dataclass
class Transfer:
    token: str
    workspace: str
    start: int
    length: int
    cursor: int = 0
    terminal: bool = False


class WorkspaceTimingModel:
    """Model-only OS/WS arrays, per-bank 1R+1W ports, RAC and WS epochs.

    A successful access issued in cycle C returns/commits at C+1. Bank port
    reservations are per-cycle; this model does not claim SRAM silicon timing.
    """

    def __init__(self, read_budget=RAC_READS, write_budget=RAC_WRITES):
        if read_budget < 0 or write_budget < 0:
            raise ValueError("RAC budgets must be non-negative")
        self.arrays = {OS: bytearray(SIZE_BYTES), WS: bytearray(SIZE_BYTES)}
        self.read_budget = read_budget
        self.write_budget = write_budget
        self.rac_cycle = None
        self.rac_reads = 0
        self.rac_writes = 0
        self.read_used = {name: {} for name in (OS, WS)}
        self.write_used = {name: {} for name in (OS, WS)}
        self.transfers = {}
        self.ws_epoch = 1
        self.ws_clear_rows = 0
        self.ws_switch_pending = False
        self.revoked_ws_epoch = None

    @staticmethod
    def _validate_workspace(workspace):
        if workspace not in (OS, WS):
            raise WorkspaceFault(f"unknown workspace: {workspace}")

    @staticmethod
    def _footprint(offset, width_bits):
        if width_bits not in (8, 16, 32, 64, 128, 256, 512):
            raise WorkspaceFault(f"unsupported access width: {width_bits}")
        size = width_bits // 8
        if not isinstance(offset, int) or offset < 0:
            raise WorkspaceFault("workspace offset must be non-negative")
        if offset % size:
            raise WorkspaceFault("workspace access is not naturally aligned")
        if offset + size > SIZE_BYTES:
            raise WorkspaceFault("workspace access exceeds 8 KiB bounds")
        first_word = offset // 8
        last_word = (offset + size - 1) // 8
        return size, [(word % BANKS, word // BANKS) for word in range(first_word, last_word + 1)]

    def _epoch_check(self, workspace, epoch, privileged):
        if workspace == OS:
            if not privileged:
                raise WorkspaceFault("OS workspace requires privileged access")
            return
        if self.ws_switch_pending or self.ws_epoch is None:
            raise WorkspaceFault("WS is revoked during domain reinitialization")
        if epoch != self.ws_epoch:
            raise WorkspaceFault("stale or revoked WS access epoch")

    def _cycle_reset(self, cycle):
        if self.rac_cycle != cycle:
            self.rac_cycle = cycle
            self.rac_reads = self.rac_writes = 0
        for workspace in (OS, WS):
            self.read_used[workspace].pop(cycle, None)
            self.write_used[workspace].pop(cycle, None)

    def _ports_available(self, workspace, lanes, direction, cycle):
        used = self.read_used[workspace].get(cycle, set())
        writes = self.write_used[workspace].get(cycle, set())
        requested = set(lanes)
        requested_banks = {bank for bank, _row in requested}
        used_read_banks = {bank for bank, _row in used}
        used_write_banks = {bank for bank, _row in writes}
        if direction == "read":
            if requested_banks & used_read_banks:
                return False, "workspace read-port conflict"
            # Same-bank, same-row read/write is serialized; different rows
            # may use the independent 1R+1W ports.
            if requested & writes:
                return False, "same-address read/write hazard"
        else:
            if requested_banks & used_write_banks:
                return False, "workspace write-port conflict"
            if requested & used:
                return False, "same-address read/write hazard"
        return True, ""

    def _commit_ports(self, workspace, lanes, direction, cycle):
        target = self.read_used if direction == "read" else self.write_used
        target[workspace].setdefault(cycle, set()).update(lanes)

    def _rac_available(self, slots):
        return (self.rac_reads + slots <= self.read_budget and
                self.rac_writes + slots <= self.write_budget)

    def _rac_commit(self, slots):
        self.rac_reads += slots
        self.rac_writes += slots

    def wload(self, workspace, offset, width_bits, cycle, *, epoch=None, privileged=False):
        self._validate_workspace(workspace)
        self._cycle_reset(cycle)
        self._epoch_check(workspace, epoch, privileged)
        size, lanes = self._footprint(offset, width_bits)
        if not self._rac_available(len(lanes)):
            return {"accepted": False, "reason": "RAC budget exhausted"}
        ok, reason = self._ports_available(workspace, lanes, "read", cycle)
        if not ok:
            return {"accepted": False, "reason": reason}
        self._commit_ports(workspace, lanes, "read", cycle)
        self._rac_commit(len(lanes))
        return {"accepted": True, "ready_cycle": cycle + ACCESS_LATENCY,
                "data": bytes(self.arrays[workspace][offset:offset + size]),
                "rac_slots": len(lanes)}

    def wstore(self, workspace, offset, data, cycle, *, epoch=None, privileged=False):
        self._validate_workspace(workspace)
        self._cycle_reset(cycle)
        self._epoch_check(workspace, epoch, privileged)
        if not isinstance(data, (bytes, bytearray)) or len(data) not in (1, 2, 4, 8, 16, 32, 64):
            raise WorkspaceFault("WSTORE payload must be 8/16/32/64/128/256/512 bits")
        width_bits = len(data) * 8
        _size, lanes = self._footprint(offset, width_bits)
        for transfer in self.transfers.values():
            if (transfer.workspace == workspace and not transfer.terminal and
                    offset < transfer.start + transfer.length and transfer.start < offset + len(data)):
                return {"accepted": False, "reason": "overlaps active XFER source reservation"}
        if not self._rac_available(len(lanes)):
            return {"accepted": False, "reason": "RAC budget exhausted"}
        ok, reason = self._ports_available(workspace, lanes, "write", cycle)
        if not ok:
            return {"accepted": False, "reason": reason}
        self._commit_ports(workspace, lanes, "write", cycle)
        self._rac_commit(len(lanes))
        self.arrays[workspace][offset:offset + len(data)] = data
        return {"accepted": True, "ready_cycle": cycle + ACCESS_LATENCY,
                "rac_slots": len(lanes)}

    def xfer_start(self, token, workspace, offset, length, *, epoch=None, privileged=False):
        self._validate_workspace(workspace)
        self._epoch_check(workspace, epoch, privileged)
        if not isinstance(token, str) or not token or token in self.transfers:
            raise WorkspaceFault("invalid or duplicate XFER token")
        if (not isinstance(offset, int) or not isinstance(length, int) or
                offset < 0 or length < 0 or offset + length > SIZE_BYTES):
            raise WorkspaceFault("XFER source range exceeds workspace bounds")
        self.transfers[token] = Transfer(token, workspace, offset, length)
        return {"accepted": True, "token": token}

    def xfer_step(self, token, cycle):
        if token not in self.transfers:
            raise WorkspaceFault("stale or unknown XFER token")
        self._cycle_reset(cycle)
        transfer = self.transfers[token]
        if transfer.cursor >= transfer.length:
            return {"complete": True, "source_read_complete": True, "bytes": 0}
        # One 64-bit beat per bank per cycle: up to 128 B/cycle. The final
        # partial beat is counted by bytes; it still consumes its bank port.
        remaining = transfer.length - transfer.cursor
        bytes_this_step = min(remaining, BANKS * 8)
        start = transfer.start + transfer.cursor
        # Keep at most one 64-bit word per physical bank in a cycle. For an
        # unaligned source, the 16-word window may require one fewer byte beat.
        first_word = start // 8
        while bytes_this_step > 0:
            last_word = (start + bytes_this_step - 1) // 8
            lanes = [(word % BANKS, word // BANKS)
                     for word in range(first_word, last_word + 1)]
            if len({bank for bank, _row in lanes}) == len(lanes):
                break
            bytes_this_step -= 1
        if bytes_this_step <= 0:
            return {"complete": False, "accepted": False,
                    "reason": "unaligned XFER cannot form a bank-conflict-free beat",
                    "bytes": 0}
        ok, reason = self._ports_available(transfer.workspace, lanes, "read", cycle)
        if not ok:
            return {"complete": False, "accepted": False, "reason": reason, "bytes": 0}
        self._commit_ports(transfer.workspace, lanes, "read", cycle)
        transfer.cursor += bytes_this_step
        complete = transfer.cursor >= transfer.length
        return {"complete": complete, "source_read_complete": complete,
                "accepted": True, "bytes": bytes_this_step,
                "ready_cycle": cycle + ACCESS_LATENCY}

    def xfer_finish(self, token, *, success=True):
        if token not in self.transfers:
            raise WorkspaceFault("stale or unknown XFER token")
        transfer = self.transfers[token]
        if transfer.cursor < transfer.length:
            raise WorkspaceFault("XFER cannot finish before all source bytes are read")
        transfer.terminal = True
        return {"terminal": True, "success": bool(success)}

    def xfer_wait(self, token):
        if token not in self.transfers:
            raise WorkspaceFault("stale or unknown XFER token")
        transfer = self.transfers[token]
        if not transfer.terminal:
            raise WorkspaceFault("XFER.WAIT before terminal completion")
        del self.transfers[token]
        return {"consumed": True}

    def begin_ws_domain_switch(self):
        if any(t.workspace == WS for t in self.transfers.values()):
            raise WorkspaceFault("drain or cancel WS XFER before domain switch")
        self.revoked_ws_epoch = self.ws_epoch
        self.ws_epoch = None
        self.ws_switch_pending = True
        self.ws_clear_rows = WORDS_PER_BANK

    def tick_ws_clear(self):
        if not self.ws_switch_pending or self.ws_clear_rows <= 0:
            return False
        row = WORDS_PER_BANK - self.ws_clear_rows
        for bank in range(BANKS):
            word = row * BANKS + bank
            start = word * 8
            self.arrays[WS][start:start + 8] = b"\x00" * 8
        self.ws_clear_rows -= 1
        return self.ws_clear_rows == 0

    def publish_ws_epoch(self, new_epoch):
        if not self.ws_switch_pending or self.ws_clear_rows:
            raise WorkspaceFault("cannot publish WS epoch before full clear")
        if not isinstance(new_epoch, int) or new_epoch < 0:
            raise WorkspaceFault("invalid WS epoch")
        if new_epoch == self.revoked_ws_epoch:
            raise WorkspaceFault("new WS epoch must differ from revoked epoch")
        self.ws_epoch = new_epoch
        self.revoked_ws_epoch = None
        self.ws_switch_pending = False
        return new_epoch
