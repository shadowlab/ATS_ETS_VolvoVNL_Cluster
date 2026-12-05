"""Offline checks for sweep_watch. Run with: python -m unittest test_sweep_watch

The end-to-end tests use a python-can virtual bus or a fake serial port, and a
fake cluster whose own output changes while one particular frame is received.
"""

import csv
import os
import tempfile
import threading
import time
import unittest

import can

import can_wake
import j1587
import j1939
import sweep_watch as sw


class ParseTest(unittest.TestCase):
    def test_hex_list(self):
        self.assertEqual(sw.parse_hex_list("FF00-FF02, FEF1"), [0xFF00, 0xFF01, 0xFF02, 0xFEF1])

    def test_payloads(self):
        self.assertEqual(sw.parse_payloads("00,FF"), [b"\x00" * 8, b"\xff" * 8])
        self.assertEqual(sw.parse_payloads("0102030405060708"), [bytes(range(1, 9))])

    def test_bits(self):
        p = sw.bit_payloads(b"\x00" * 8)
        self.assertEqual(len(p), 64)
        self.assertEqual(p[0], b"\x01" + b"\x00" * 7)
        self.assertEqual(p[63], b"\x00" * 7 + b"\x80")
        self.assertEqual(len(sw.candidates([0xFF00], [0x21], [b"\x00" * 8], bits=True)), 64)


    def test_j1708_candidates(self):
        got = sw.j1708_candidates([0x80], [0x54, 0x80, 0xC2, 0xFE, 0xFF], [0x00])
        self.assertEqual(got, [(0x80, 0x54, b"\x00"), (0x80, 0x80, b"\x00\x00"), (0x80, 0xC2, b"\x02\x00\x00")])
        self.assertEqual(len(sw.j1708_candidates([0x80, 0x90], range(0, 254), [0x00, 0xFF])), 2 * 254 * 2)


class FakePort:
    """A serial port that remembers when each frame was last written."""

    def __init__(self):
        self.last_write = {}

    def write(self, data):
        self.last_write[bytes(data)] = time.time()


class ClusterPort(FakePort):
    """A FakePort whose 'cluster' answers PID 245 with a new value each time the target frame is written."""

    def __init__(self, watch, target):
        super().__init__()
        self.watch = watch
        self.target = target
        self.n = 0

    def write(self, data):
        super().write(data)
        if bytes(data) == self.target:
            self.n += 1
            self.watch.observe_j1708(j1587.make_frame(140, [245, self.n & 0xFF, 0, 0, 0]))


class J1708SweepTest(unittest.TestCase):
    def test_finds_only_the_target_frame(self):
        target = j1587.make_frame(0x80, bytes([0x54, 0xFF]))
        watch = sw.BusWatch()
        port = ClusterPort(watch, target)
        watch.observe_j1708(j1587.make_frame(140, [245, 0, 0, 0, 0]))
        cands = sw.j1708_candidates([0x80, 0x90], [0x53, 0x54, 0x55], [0x00, 0xFF])
        out = tempfile.mkdtemp()
        hits = sw.run_sweep(None, cands, out, dwell=0.2, settle=0.1, recover=0.1,
                            log=lambda *_: None, transport=sw.J1708Transport(port), watch=watch)
        with open(os.path.join(out, "hits.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(hits, 1)
        self.assertEqual((rows[0]["sa"], rows[0]["pgn"], rows[0]["payload"], rows[0]["name"]),
                         ("80", "00054", "ff", "Road speed"))
        with open(os.path.join(out, "review.html")) as f:
            self.assertIn("MID 80<br>PID 00054 Road speed", f.read())
        self.assertIn(j1587.make_frame(0x90, bytes([0x55, 0x00])), port.last_write)

    def test_periodic_writer_stops(self):
        port = FakePort()
        w = sw.PeriodicWriter(port, b"\x01\x02", 0.05)
        time.sleep(0.12)
        w.stop()
        seen = port.last_write[b"\x01\x02"]
        time.sleep(0.15)
        self.assertEqual(port.last_write[b"\x01\x02"], seen)

    def test_swept_payload_byte(self):
        out = sw.parse_payloads("XX40404040404040")
        self.assertEqual(len(out), 256)
        self.assertEqual(out[0x11], bytes.fromhex("1140404040404040"))
        self.assertEqual(sw.parse_payloads("40XX000000000000")[2], bytes.fromhex("4002000000000000"))

    def test_pdu1_candidate_keeps_destination(self):
        sender = type("S", (), {"set": lambda self, n, p, m: setattr(self, "msg", m), "remove": lambda self, n: None})()
        t = sw.CanTransport(None, sender=sender)
        t.start(0x11, 0xEF17, bytes(8), 0.1)
        self.assertEqual(sender.msg.arbitration_id, 0x18EF1711)
        t.start(0x11, 0xFF02, bytes(8), 0.1)
        self.assertEqual(sender.msg.arbitration_id, 0x18FF0211)

    def test_keepalive_frames(self):
        self.assertEqual(sw.parse_j1587("90 2C C0"), j1587.make_frame(0x90, b"\x2c\xc0"))
        with self.assertRaises(SystemExit):
            sw.parse_j1587("90")
        port = FakePort()
        args = type("A", (), {"j1708_keep": ["90 2C C0", "90 54 3E"], "j1708_keep_period": 0.05})()
        w = sw.start_keep(port, args)
        time.sleep(0.2)
        w.stop()
        self.assertIn(j1587.make_frame(0x90, b"\x2c\xc0"), port.last_write)
        self.assertIn(j1587.make_frame(0x90, b"\x54\x3e"), port.last_write)
        self.assertIsNone(sw.start_keep(port, type("A", (), {"j1708_keep": []})()))


class NoWatchTest(unittest.TestCase):
    def test_sweep_without_bus_watch_writes_windows_and_no_hits(self):
        with tempfile.TemporaryDirectory() as d:
            sent = []

            class Task:
                def stop(self):
                    pass

            class Transport:
                labels = ("MID", "PID")

                def start(self, sa, pgn, payload, period):
                    sent.append((sa, pgn))
                    return Task()

                def name(self, pgn):
                    return ""

            cands = [(0x80, 0x10 + i, b"\x00") for i in range(3)]
            hits = sw.run_sweep(None, cands, d,
                                dwell=0.1, settle=0.05, transport=Transport())
            self.assertEqual(hits, 0)
            self.assertEqual(len(sent), 3)
            with open(os.path.join(d, "windows.csv"), newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 3)
            self.assertLess(float(rows[0]["start"]), float(rows[0]["end"]))


class FakeCluster:
    """Sends a clock frame that always changes, a status frame, and changes the status while TARGET arrives."""

    def __init__(self, channel, target_id, answer_requests=True):
        self.bus = can.Bus(interface="virtual", channel=channel)
        self.target_id = target_id
        self.answer_requests = answer_requests
        self.last_seen = 0.0
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        n = 0
        next_send = 0.0
        while self.running:
            msg = self.bus.recv(timeout=0.01)
            if msg and msg.arbitration_id == self.target_id:
                self.last_seen = time.time()
            if msg and j1939.parse_id(msg.arbitration_id)[1] == 0xEA00 and self.answer_requests:
                self.bus.send(can.Message(arbitration_id=j1939.make_id(0xEE00, 0x17), data=[0] * 8,
                                          is_extended_id=True))
            if time.time() >= next_send:
                n += 1
                speed = 0x40 if time.time() - self.last_seen < 0.3 else 0x00
                self.bus.send(can.Message(arbitration_id=j1939.make_id(0xFEE6, 0x17), data=[n & 0xFF] * 8,
                                          is_extended_id=True))
                self.bus.send(can.Message(arbitration_id=j1939.make_id(0xFEC1, 0x17), data=[speed] * 8,
                                          is_extended_id=True))
                next_send = time.time() + 0.1

    def close(self):
        self.running = False
        time.sleep(0.05)
        self.bus.shutdown()


class BusWatchTest(unittest.TestCase):
    def test_learns_noise_and_reports_changes(self):  # noqa
        w = sw.BusWatch()
        w.observe(("CAN", 0xFEE6), b"\x01")
        w.observe(("CAN", 0xFEC1), b"\x00")
        t = threading.Thread(target=lambda: [w.observe(("CAN", 0xFEE6), bytes([i])) or time.sleep(0.05)
                                             for i in range(2, 12)])
        t.start()
        w.learn(0.6, log=lambda *_: None)
        t.join()
        self.assertIn(("CAN", 0xFEE6), w.noisy)
        self.assertNotIn(("CAN", 0xFEC1), w.noisy)
        w.mark()
        w.observe(("CAN", 0xFEE6), b"\x99")
        self.assertEqual(w.changes(), [])
        w.observe(("CAN", 0xFEC1), b"\x40")
        w.observe(("CAN", 0xFEC1), b"\x00")      # back again before the window ends: still a change
        w.observe(("J1708", 140, 245, None), b"\xf5\x04")
        self.assertEqual(len(w.changes()), 2)

    def test_repeat_offender_becomes_noise(self):
        w = sw.BusWatch(noisy_after=2)
        key = ("J1708", 140, 251, None)
        w.blame([key], log=lambda *_: None)
        self.assertNotIn(key, w.noisy)
        w.blame([key], log=lambda *_: None)
        self.assertIn(key, w.noisy)

    def test_j1708_keys(self):
        w = sw.BusWatch()
        w.observe_j1708(j1587.make_frame(140, [254, 128, 4, 0xd4, 0x80]))
        w.observe_j1708(j1587.make_frame(140, [254, 127, 4, 0xd4, 0xc2]))
        w.observe_j1708(j1587.make_frame(140, [245, 4, 1, 2, 3, 4]))
        self.assertEqual(len(w.latest), 3)

    def test_sweep_finds_target(self):
        channel = "bus_watch_sweep"
        target_id = j1939.make_id(0xFF02, 0x27)
        cluster = FakeCluster(channel, target_id)
        bus = can.Bus(interface="virtual", channel=channel)
        watch = sw.BusWatch()
        transport = sw.CanTransport(bus, sender=can_wake.CanSender(bus, on_rx=watch.observe_can))
        out = tempfile.mkdtemp()
        try:
            watch.learn(0.6, log=lambda *_: None)
            cands = sw.candidates([0xFF00, 0xFF01, 0xFF02, 0xFF03], [0x27], sw.parse_payloads("40"))
            hits = sw.run_sweep(bus, cands, out, dwell=0.4, settle=0.3,
                                recover=0.5, log=lambda *_: None, transport=transport, watch=watch)
        finally:
            transport.sender.close()
            bus.shutdown()
            cluster.close()
        rows = sw.read_rows(os.path.join(out, "hits.csv"))
        self.assertEqual(hits, 1)
        self.assertEqual((rows[0]["sa"], rows[0]["pgn"]), ("27", "0FF02"))
        self.assertIn("FEC1", rows[0]["bus"])
        self.assertNotIn("FEE6", rows[0]["bus"])


class CheckTest(unittest.TestCase):
    def test_passes_when_the_cluster_is_heard(self):
        channel = "check_heard"
        cluster = FakeCluster(channel, 0)
        bus = can.Bus(interface="virtual", channel=channel)
        sender = can_wake.CanSender(bus, can_wake.heartbeats(0x27, 1000, 0, 13.8))
        try:
            time.sleep(0.3)
            ok = sw.run_check(sender, None, True, 0.5, 2000, 1000, recover=0.0, log=lambda *_: None)
        finally:
            sender.close()
            bus.shutdown()
            cluster.close()
        self.assertTrue(ok)

    def test_fails_when_nothing_is_heard(self):
        bus = can.Bus(interface="virtual", channel="check_silent")
        sender = can_wake.CanSender(bus, can_wake.heartbeats(0x27, 1000, 0, 13.8))
        try:
            ok = sw.run_check(sender, None, True, 0.3, 2000, 1000, recover=0.0, log=lambda *_: None)
        finally:
            sender.close()
            bus.shutdown()
        self.assertFalse(ok)


class BusCheckTest(unittest.TestCase):
    def run_bus_check(self, answer):
        channel = f"buscheck_{answer}"
        cluster = FakeCluster(channel, 0, answer_requests=answer)
        bus = can.Bus(interface="virtual", channel=channel)
        watch = sw.BusWatch()
        sender = can_wake.CanSender(bus, on_rx=watch.observe_can)
        try:
            time.sleep(0.3)
            return sw.bus_check(sender, watch, True, log=lambda *_: None)
        finally:
            sender.close()
            bus.shutdown()
            cluster.close()

    def test_claim_answer_passes(self):
        self.assertTrue(self.run_bus_check(True))

    def test_no_answer_fails(self):
        self.assertFalse(self.run_bus_check(False))


if __name__ == "__main__":
    unittest.main()
