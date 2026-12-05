#!/usr/bin/env python3
"""NEX-T023: OS/WS bank timing, RAC, XFER and protection-epoch tests."""
import unittest

from workspace_timing_model import OS, WS, WorkspaceFault, WorkspaceTimingModel


class WorkspaceTimingT023Tests(unittest.TestCase):
    def test_independent_arrays_and_one_cycle_access(self):
        m = WorkspaceTimingModel()
        osw = m.wstore(OS, 0, b"OS-data!", 0, privileged=True)
        wsw = m.wstore(WS, 0, b"WS-data!", 0, epoch=1)
        self.assertTrue(osw["accepted"])
        self.assertTrue(wsw["accepted"])
        self.assertEqual(osw["ready_cycle"], 1)
        self.assertEqual(wsw["ready_cycle"], 1)
        osr = m.wload(OS, 0, 64, 1, privileged=True)
        wsr = m.wload(WS, 0, 64, 1, epoch=1)
        self.assertEqual(osr["data"], b"OS-data!")
        self.assertEqual(wsr["data"], b"WS-data!")

    def test_read_read_and_write_write_conflict_per_bank(self):
        m = WorkspaceTimingModel()
        first = m.wload(WS, 0, 64, 0, epoch=1)
        second = m.wload(WS, 128, 64, 0, epoch=1)  # same bank, different row
        self.assertTrue(first["accepted"])
        self.assertFalse(second["accepted"])
        self.assertIn("read-port", second["reason"])

        m = WorkspaceTimingModel()
        first = m.wstore(WS, 0, b"12345678", 0, epoch=1)
        second = m.wstore(WS, 128, b"abcdefgh", 0, epoch=1)
        self.assertTrue(first["accepted"])
        self.assertFalse(second["accepted"])
        self.assertIn("write-port", second["reason"])

    def test_one_read_and_one_write_per_bank_different_rows(self):
        m = WorkspaceTimingModel()
        write = m.wstore(WS, 0, b"12345678", 0, epoch=1)
        read = m.wload(WS, 128, 64, 0, epoch=1)
        self.assertTrue(write["accepted"])
        self.assertTrue(read["accepted"])
        m = WorkspaceTimingModel()
        m.wstore(WS, 0, b"12345678", 0, epoch=1)
        same_address = m.wload(WS, 0, 64, 0, epoch=1)
        self.assertFalse(same_address["accepted"])
        self.assertIn("hazard", same_address["reason"])

    def test_rac_denial_is_atomic_and_does_not_reserve_ports(self):
        m = WorkspaceTimingModel(read_budget=3, write_budget=3)
        wide = m.wload(WS, 0, 256, 0, epoch=1)
        self.assertFalse(wide["accepted"])
        self.assertIn("RAC", wide["reason"])
        narrow = m.wload(WS, 0, 64, 0, epoch=1)
        self.assertTrue(narrow["accepted"])

    def test_xfer_shares_workspace_read_ports_and_reserves_source(self):
        m = WorkspaceTimingModel()
        m.wstore(WS, 0, bytes(range(64)), 0, epoch=1)
        m.wstore(WS, 64, bytes(range(64)), 0, epoch=1)
        m.xfer_start("x1", WS, 0, 256, epoch=1)
        beat1 = m.xfer_step("x1", 1)
        self.assertTrue(beat1["accepted"])
        self.assertEqual(beat1["bytes"], 128)
        same_bank_load = m.wload(WS, 0, 64, 1, epoch=1)
        self.assertFalse(same_bank_load["accepted"])
        self.assertIn("read-port", same_bank_load["reason"])
        opposite_array = m.wload(OS, 0, 64, 1, privileged=True)
        self.assertTrue(opposite_array["accepted"])
        overlapping_store = m.wstore(WS, 0, b"12345678", 1, epoch=1)
        self.assertFalse(overlapping_store["accepted"])
        self.assertIn("XFER source reservation", overlapping_store["reason"])
        beat2 = m.xfer_step("x1", 2)
        self.assertTrue(beat2["source_read_complete"])
        self.assertEqual(beat2["bytes"], 128)
        still_reserved = m.wstore(WS, 0, b"12345678", 2, epoch=1)
        self.assertFalse(still_reserved["accepted"])
        m.xfer_finish("x1")
        released = m.wstore(WS, 0, b"12345678", 3, epoch=1)
        self.assertTrue(released["accepted"])
        m.xfer_wait("x1")
        with self.assertRaises(WorkspaceFault):
            m.xfer_step("x1", 4)

    def test_ws_domain_switch_revokes_then_clears_64_rows(self):
        m = WorkspaceTimingModel()
        m.wstore(WS, 0, b"SECRET!!", 0, epoch=1)
        m.begin_ws_domain_switch()
        with self.assertRaises(WorkspaceFault):
            m.wload(WS, 0, 64, 1, epoch=1)
        with self.assertRaises(WorkspaceFault):
            m.publish_ws_epoch(2)
        for _ in range(63):
            self.assertFalse(m.tick_ws_clear())
        self.assertTrue(m.tick_ws_clear())
        m.publish_ws_epoch(2)
        with self.assertRaises(WorkspaceFault):
            m.wload(WS, 0, 64, 64, epoch=1)
        result = m.wload(WS, 0, 64, 64, epoch=2)
        self.assertTrue(result["accepted"])
        self.assertEqual(result["data"], bytes(8))

    def test_domain_switch_requires_xfer_to_be_drained(self):
        m = WorkspaceTimingModel()
        m.xfer_start("active", WS, 0, 8, epoch=1)
        with self.assertRaises(WorkspaceFault):
            m.begin_ws_domain_switch()
        step = m.xfer_step("active", 0)
        self.assertTrue(step["source_read_complete"])
        m.xfer_finish("active")
        m.xfer_wait("active")
        m.begin_ws_domain_switch()
        self.assertTrue(m.ws_switch_pending)


if __name__ == "__main__":
    unittest.main()
