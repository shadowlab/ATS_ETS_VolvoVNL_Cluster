import threading
import time
import unittest

import can

import can_wake
import j1939
import tp_probe as tp


class FakeCluster:
    """SA 17 on a virtual bus: CTS for one PGN, abort (reason 1) otherwise, EOM ack after the data."""

    def __init__(self, channel, take_pgn):
        self.bus = can.Bus(interface="virtual", channel=channel)
        self.take = take_pgn
        self.got = []
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _send(self, pgn, da, data):
        self.bus.send(can_wake.build_message(pgn, 0x17, data, da=da))

    def _run(self):
        expect = {}
        while self.running:
            self._send(0xFEF5, 0xFF, b"\xFF" * 8)   # keep KeyGate open
            msg = self.bus.recv(timeout=0.05)
            if msg is None:
                continue
            _, pgn, sa, da = j1939.parse_id(msg.arbitration_id)
            if da != 0x17:
                continue
            d = bytes(msg.data)
            if pgn == tp.TP_CM and d[0] == tp.RTS:
                want = d[5] | d[6] << 8 | d[7] << 16
                if want == self.take:
                    expect[sa] = (d[3], want)
                    self._send(tp.TP_CM, sa, bytes([tp.CTS, d[3], 1, 0xFF, 0xFF]) + d[5:8])
                else:
                    self._send(tp.TP_CM, sa, bytes([tp.ABORT, 1, 0xFF, 0xFF, 0xFF]) + d[5:8])
            elif pgn == tp.TP_DT and sa in expect:
                self.got.append(d)
                n, want = expect[sa]
                if d[0] == n:
                    self._send(tp.TP_CM, sa, bytes([tp.EOM_ACK, 16, 0, n, 0xFF]) + bytes([want & 0xFF, want >> 8 & 0xFF, want >> 16]))
                    del expect[sa]

    def close(self):
        self.running = False
        self.thread.join(timeout=1)
        self.bus.shutdown()


class TestFrames(unittest.TestCase):
    def test_rts_and_packets(self):
        self.assertEqual(tp.rts(0xFF2B, 16), bytes([0x10, 16, 0, 3, 0xFF, 0x2B, 0xFF, 0x00]))
        self.assertEqual(tp.bam(0xEF00, 9)[0], 0x20)
        p = tp.data_packets(16, 0x55)
        self.assertEqual(len(p), 3)
        self.assertEqual(p[2], bytes([3, 0x55, 0x55, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF]))

    def test_pgn_list(self):
        pgns = tp.pgn_list("FF00-FF02,PDU1")
        self.assertEqual(pgns[:3], [0xFF00, 0xFF01, 0xFF02])
        self.assertIn(0x0100, pgns)
        self.assertNotIn(0xEA00, pgns)
        self.assertNotIn(0xD900, pgns)


class TestProbe(unittest.TestCase):
    def test_transfer(self):
        cluster = FakeCluster("tp", 0xFF2B)
        ours = can.Bus(interface="virtual", channel="tp")
        probe = tp.Probe(None, timeout=0.5, fill=0x55)
        sender = can_wake.CanSender(ours, [], on_rx=probe.on_rx)
        probe.sender = sender
        try:
            self.assertEqual(probe.transfer(0x03, 0xFF2B, 16), "cts, sent 3, eom")
            self.assertEqual(len(cluster.got), 3)
            self.assertTrue(probe.transfer(0x05, 0xFF00, 16).startswith("abort 1"))
        finally:
            sender.close()
            cluster.close()
            ours.shutdown()

    def test_no_answer(self):
        ours = can.Bus(interface="virtual", channel="tp2")
        probe = tp.Probe(None, timeout=0.2)
        sender = can_wake.CanSender(ours, [], on_rx=probe.on_rx)
        probe.sender = sender
        try:
            self.assertEqual(probe.transfer(0x03, 0xFF2B, 16), "none")
        finally:
            sender.close()
            ours.shutdown()


if __name__ == "__main__":
    unittest.main()
