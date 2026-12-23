"""Offline checks for telltale_step.py: plan parsing and background frame swapping."""

import time
import unittest

import can

import can_wake
import telltale_step as ts


class FakePort:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(bytes(data))

    def read(self, n):
        time.sleep(0.002)
        return b""


class TestPlan(unittest.TestCase):
    def test_parse(self):
        steps = ts.parse_plan([
            "# comment",
            "say: watch the P lamp",
            "after: J 90 46 00",
            "P on | J 90 46 80 | C FECA:00:40 FF 64 00 01 01 FF FF @1",
            "after:",
            "wait",
        ])
        self.assertEqual(len(steps), 2)
        a, b = steps
        self.assertEqual(a["label"], "P on")
        self.assertEqual(a["say"], ["watch the P lamp"])
        self.assertEqual(a["frames"][0].payload, bytes([0x90, 0x46, 0x80, (-(0x90 + 0x46 + 0x80)) & 0xFF]))
        self.assertEqual(a["frames"][1].period, 1.0)
        self.assertEqual(a["frames"][1].key, ("C", (0xFECA,), (0x00,)))
        self.assertEqual(len(a["after"]), 1)
        self.assertEqual(b["frames"], [])
        self.assertEqual(b["after"], [])

    def test_sa_range(self):
        f = ts.parse_frame("C FE40:01-FD:55 @0.5")
        self.assertEqual(len(f.payload), 0xFD - 1)   # 01-FD without 17
        self.assertEqual(f.period, 0.5)

    def test_lists(self):
        f = ts.parse_frame("C FF00,FF03-FF05:00,0B,17:55 @1")
        self.assertEqual(len(f.payload), 4 * 2)   # 17 (the cluster) is skipped
        self.assertEqual(f.key, ("C", (0xFF00, 0xFF03, 0xFF04, 0xFF05), (0x00, 0x0B)))

    def test_priority(self):
        f = ts.parse_frame("C FF02/3:11:FC 81 01 FE 00 32 00 FF @0.01")
        self.assertEqual(f.payload[0].arbitration_id, 0x0CFF0211)
        self.assertEqual(f.key, ("C", (0xFF02,), (0x11,)))
        f = ts.parse_frame("C FF00-FF01,FF03/3:11:55")
        self.assertEqual([m.arbitration_id for m in f.payload], [0x0CFF0011, 0x0CFF0111, 0x0CFF0311])
        self.assertEqual(ts.parse_frame("C FF02:11:00").payload[0].arbitration_id, 0x18FF0211)
        with self.assertRaises(ValueError):
            ts.parse_frame("C FF02/9:11:00")

    def test_pdu1_destination(self):
        self.assertEqual(ts.parse_frame("C 0103:05:7D").payload[0].arbitration_id, 0x18010305)
        self.assertEqual(ts.parse_frame("C 0100:05:7D").payload[0].arbitration_id, 0x1801FF05)
        self.assertEqual(ts.parse_frame("C EF17:03:00").payload[0].arbitration_id, 0x18EF1703)
        self.assertEqual(ts.parse_frame("C FF17:03:00").payload[0].arbitration_id, 0x18FF1703)

    def test_bad_line(self):
        with self.assertRaises(ValueError):
            ts.parse_plan(["x | Q 12"])

    def test_builtin_plans_load(self):
        for name in ("clear", "bits", "warn", "lights", "dm1", "srs", "groups", "battery", "narrow", "single", "fields", "can_groups", "can_next", "can_reboot", "sid200", "groups2", "confirm", "std_groups", "dm1_spn", "std_narrow", "cc", "cc_fields", "def_lamp", "gear", "gear2", "rate", "vecu_fast", "vecu_bytes", "mask", "wired", "lcm_sa", "lcm_j1708", "can3", "lcm_turn", "lcm_bits", "gear6"):
            _, steps = ts.load_plan(name)
            self.assertTrue(steps, name)


class TestRunner(unittest.TestCase):
    def setUp(self):
        self.bus = can.Bus(interface="virtual", channel="tt", receive_own_messages=False)
        self.hb = can_wake.heartbeats(0x27, 0, 0, 13.8) + ts.engine_fill()
        self.can = can_wake.CanSender(self.bus, self.hb)
        self.port = FakePort()
        self.j = ts.J1708Sender(self.port)
        self.bg = [ts.parse_frame(ts.VECU_PRESENT)]
        self.j.set("bg " + self.bg[0].text, self.bg[0].period, self.bg[0].payload)
        self.r = ts.Runner(self.can, self.j, self.hb, self.bg)

    def tearDown(self):
        self.j.close()
        self.can.close()
        self.bus.shutdown()

    def test_step_replaces_background(self):
        self.r.step([ts.parse_frame("J 90 2C C1"), ts.parse_frame("C FECA:00:40 FF 64 00 01 01 FF FF")])
        self.assertNotIn("bg " + self.bg[0].text, self.j.frames)
        self.assertNotIn("DM1", self.can.frames)
        self.assertIn("step 0", self.j.frames)
        self.r.stop()
        self.assertIn("bg " + self.bg[0].text, self.j.frames)
        self.assertIn("DM1", self.can.frames)
        self.assertNotIn("step 0", self.j.frames)
        self.assertFalse([n for n in self.can.frames if n.startswith("step")])

    def test_step_replaces_engine_fill(self):
        self.assertEqual(len(ts.engine_fill()), 60)
        self.r.step([ts.parse_frame("C FEF5:00,03:55 @1")])
        self.assertNotIn("ENG FEF5", self.can.frames)
        self.assertIn("ENG FEE5", self.can.frames)
        self.r.stop()
        self.assertIn("ENG FEF5", self.can.frames)

    def test_spread(self):
        self.r.step([ts.parse_frame("C FF00-FF3F:00,03:55 @1")])
        times = sorted(e[1] for e in self.can.sched.entries if e[0].startswith("step"))
        self.assertEqual(len(times), 128)
        self.assertGreater(times[-1] - times[0], 0.9)
        self.r.stop()

    def test_spread_across_lines(self):
        self.r.step([ts.parse_frame(f"C EF17:03,05:{b:02X} 00 @1") for b in range(32)])
        times = sorted(e[1] for e in self.can.sched.entries if e[0].startswith("step"))
        self.assertEqual(len(times), 64)
        self.assertGreater(times[-1] - times[0], 0.9)
        self.r.stop()

    def test_frames_written(self):
        self.r.step([ts.parse_frame("J 90 46 80")])
        time.sleep(0.3)
        self.r.stop()
        self.assertIn(bytes.fromhex("90 46 80") + bytes([(-(0x90 + 0x46 + 0x80)) & 0xFF]), self.port.written)


class TestKeyGate(unittest.TestCase):
    def test_sends_only_while_cluster_talks(self):
        a = can.Bus(interface="virtual", channel="kg")
        cluster = can.Bus(interface="virtual", channel="kg")
        gate = ts.KeyGate(a, off_after=0.2)
        msg = can_wake.build_message(0xF004, 0x00, bytes(8))
        gate.send(msg)
        self.assertIsNotNone(cluster.recv(0.1))          # awake at start
        time.sleep(0.3)
        gate.send(msg)
        self.assertIsNone(cluster.recv(0.1))             # cluster quiet: dropped
        cluster.send(can_wake.build_message(0xFEAE, 0x17, bytes(8)))
        gate.recv(0.1)
        gate.send(msg)
        self.assertIsNotNone(cluster.recv(0.1))          # heard it again: sending
        a.shutdown()
        cluster.shutdown()


class TestWatchdog(unittest.TestCase):
    def test_restart_after_sender_dies(self):
        import argparse
        args = argparse.Namespace(interface="virtual", channel="wd", bitrate=250000, sample_point=85, fclk=None)
        bus = can.Bus(interface="virtual", channel="wd")
        hb = can_wake.heartbeats(0x27, 0, 0, 13.8)
        sender = can_wake.CanSender(bus, hb)
        j = ts.J1708Sender(FakePort())
        runner = ts.Runner(sender, j, hb, [])
        runner.step([ts.parse_frame("C FF00-FF0F:00:55")])
        dog = ts.CanWatchdog(args, runner, bus, check=0.2, log=lambda *a: None)
        try:
            sender.running = False          # the sender thread stops, as after a cluster reboot
            sender.thread.join(timeout=1)
            for _ in range(50):
                if dog.restarts:
                    break
                time.sleep(0.1)
            self.assertEqual(dog.restarts, 1)
            self.assertIsNot(runner.can, sender)
            self.assertTrue(runner.can.thread.is_alive())
            self.assertIn("EEC1", runner.can.frames)
            self.assertEqual(len([n for n in runner.can.frames if n.startswith("step")]), 16)
            runner.stop()
            self.assertFalse([n for n in runner.can.frames if n.startswith("step")])
        finally:
            j.close()
            dog.close()


    def test_gs_usb_restarts_controller_in_place(self):
        import argparse
        import canbus
        bus = can.Bus(interface="virtual", channel="wd2")
        bus.vnl_timing = object()            # looks like a gs_usb bus from canbus.open_gs_usb
        calls = []
        saved = canbus.set_gs_usb_mode, canbus.open_bus
        canbus.set_gs_usb_mode = lambda b, **k: calls.append(b)
        canbus.open_bus = lambda a: self.fail("must not reopen")
        sender = can_wake.CanSender(bus, can_wake.heartbeats(0x27, 0, 0, 13.8))
        j = ts.J1708Sender(FakePort())
        runner = ts.Runner(sender, j, [], [])
        dog = ts.CanWatchdog(argparse.Namespace(), runner, bus, check=60, log=lambda *a: None)
        try:
            dog.restart("test")
            self.assertEqual(calls, [bus])
            self.assertIs(dog.bus, bus)
            self.assertTrue(runner.can.thread.is_alive())
        finally:
            canbus.set_gs_usb_mode, canbus.open_bus = saved
            j.close()
            dog.running = False
            runner.can.close()
            bus.shutdown()


if __name__ == "__main__":
    unittest.main()
