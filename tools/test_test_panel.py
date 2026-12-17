"""Offline checks for test_panel.py: the frames each control produces."""

import unittest

import j1939
import test_panel as tp


def can_by_key(state):
    out = {}
    for name, (period, msg) in tp.can_frames(state).items():
        _, pgn, sa, _ = j1939.parse_id(msg.arbitration_id)
        out[(pgn, sa)] = bytes(msg.data)
    return out


class Frames(unittest.TestCase):
    def state(self, **kw):
        return tp.clean(tp.DEFAULTS, kw)

    def test_defaults_keep_heartbeat(self):
        f = can_by_key(self.state())
        for key in [(0xF004, 0x00), (0xFEEE, 0x00), (0xFEEF, 0x00), (0xFECA, 0x00), (0xFF02, 0x11),
                    (0xFF2B, 0x11), (0xFEF1, 0x11), (0xFEF7, 0x11), (0xFEC0, 0x00), (0xFF25, 0x37), (0xFE56, 0x00)]:
            self.assertIn(key, f)
        self.assertEqual(f[(0xFF25, 0x37)], bytes.fromhex("03C0FFFFFFFFCCFF"))   # LCM idle
        self.assertEqual(f[(0xFEC0, 0x00)], b"\xFF" * 8)
        self.assertEqual(f[(0xFEF8, 0x03)][4:6], round(353 / 0.03125).to_bytes(2, "little"))   # sump 80 C
        self.assertEqual(f[(0xFD7C, 0x00)], bytes(8))                                            # no regen
        j = tp.j1708_frames(self.state())
        self.assertEqual(j["VECU present"][1][:3], bytes.fromhex("902CC0"))
        self.assertEqual(j["airbag"][1][:3], bytes.fromhex("E82CC0"))
        self.assertEqual(j["ABS"][1][:3], bytes.fromhex("883100"))

    def test_speed_rpm(self):
        f = can_by_key(self.state(kmh=80, rpm=1000))
        self.assertEqual(f[(0xFF02, 0x11)][4:6], bytes([0x00, 0x50]))
        self.assertEqual(f[(0xF004, 0x00)][3:5], (8000).to_bytes(2, "little"))

    def test_lights(self):
        cases = {("left", False): 0x07, ("right", False): 0x13, ("hazard", False): 0x17,
                 ("left", True): 0x0B, ("right", True): 0x23, ("hazard", True): 0x2B}
        for (turn, fast), byte1 in cases.items():
            self.assertEqual(can_by_key(self.state(turn=turn, fast_flash=fast))[(0xFF25, 0x37)][0], byte1)
        f = can_by_key(self.state(high_beam=True, dash_bright=True, night=True))[(0xFF25, 0x37)]
        self.assertEqual((f[1], f[6], f[7]), (0xC1, 0xCD, 0x7F))

    def test_lcd_and_lamps(self):
        f = can_by_key(self.state(cruise="on", engine_brake="2", mil=True, red_stop=True, def_pct=50,
                                  sump_hot=True, regen=True))
        self.assertEqual(f[(0xFEF1, 0x11)][3], 0x01)
        self.assertEqual(f[(0xFF2B, 0x11)][1], 0x60)
        self.assertEqual(f[(0xFECA, 0x00)][0], 0x50)
        self.assertEqual(f[(0xFE56, 0x00)][0], 125)
        self.assertEqual(f[(0xFEF8, 0x03)], b"\x55" * 8)
        self.assertEqual(f[(0xFD7C, 0x00)], b"\x55" * 8)
        j = tp.j1708_frames(self.state(park=True, tcs=True, traction=True, airbag="check", trailer_abs=True))
        self.assertEqual(j["P"][1][:3], bytes.fromhex("904680"))
        self.assertEqual(j["TCS"][1][:4], bytes.fromhex("88970501"))
        self.assertEqual(j["TCS"][0], 0.2)
        self.assertEqual(j["airbag"][1][:3], bytes.fromhex("E82CC4"))
        self.assertEqual(j["trailer ABS"][1][:5], bytes.fromhex("88D1020101"))
        self.assertEqual(tp.j1708_frames(self.state(traction=True))["TCS"][1][:4], bytes.fromhex("88970400"))
        self.assertEqual(tp.j1708_frames(self.state(tcs=True))["TCS"][1][:4], bytes.fromhex("88970101"))
        self.assertEqual(can_by_key(self.state(park=True))[(0xFEF1, 0x11)][0], 0xF7)

    def test_clean(self):
        s = tp.clean(tp.DEFAULTS, {"kmh": 999, "turn": "LEFT", "airbag": "bogus", "nope": 1, "abs": "ON"})
        self.assertEqual((s["kmh"], s["turn"], s["airbag"], s["abs"]), (160, "left", "off", "on"))
        self.assertNotIn("nope", s)


class FakeSender:
    def __init__(self):
        self.frames, self.sets = {}, 0

    def set(self, name, period, frame):
        self.frames[name] = (period, frame)
        self.sets += 1

    def remove(self, name):
        self.frames.pop(name, None)


class TruckSync(unittest.TestCase):
    def test_only_changed_frames_reset(self):
        can_s, j_s = FakeSender(), FakeSender()
        truck = tp.Truck(can_s, j_s)
        before = can_s.sets
        truck.apply({"kmh": 50})
        self.assertEqual(can_s.sets - before, 2)        # FF02 and CCVS1 carry speed
        truck.apply({"regen": True})
        self.assertEqual(bytes(can_s.frames["DPFC1"][1].data), b"\x55" * 8)
        truck.apply({"regen": False})
        self.assertEqual(bytes(can_s.frames["DPFC1"][1].data), bytes(8))
        truck.apply({"abs": "on"})
        self.assertEqual(j_s.frames["ABS"][1][:3], bytes.fromhex("883101"))
        truck.apply({"abs": "silent"})
        self.assertNotIn("ABS", j_s.frames)


if __name__ == "__main__":
    unittest.main()
