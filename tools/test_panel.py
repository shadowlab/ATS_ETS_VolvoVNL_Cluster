"""Browser test panel: drive every mapped gauge and lamp by hand, no game needed.

    python test_panel.py --interface gs_usb --channel 0 --port COM11

then open http://localhost:8080. Every control changes the frames being sent
right away. The heartbeat always runs, as in telltale_step.py: engine frames
from SA 00 with the FEC0-FEFF fill (all FF), FF02/FF2B/VEP1/CCVS1 from the
VECU (SA 11), and J1708 `90 2C C0`, `E8 2C C0`, `80 2C C0` (VECU, airbag ECU
and engine present). CAN goes out only while the cluster is heard (KeyGate),
so an A:3 cycle never meets a stalled adapter. --port is optional; without it
only CAN controls work. What each control sends is in docs/messages.md.
"""

import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import can_wake
import canbus
import j1587
import telltale_step
from can_send import build_message

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "test_panel.html")
VECU = 0x11
LCM = 0x37

DEFAULTS = {
    "rpm": 0, "kmh": 0, "coolant_c": 85, "oil_kpa": 300, "def_pct": 80,
    "park": False, "idle": "off", "cruise": "none", "engine_brake": "none",
    "turn": "off", "fast_flash": False, "high_beam": False, "dash_bright": False, "night": False,
    "mil": False, "red_stop": False, "amber": False, "protect": False,
    "abs": "off", "tcs": False, "traction": False, "trailer_abs": False, "glow": False,
    "water_in_fuel": False, "retarder_hot": False, "sump_hot": False, "regen": False,
    "airbag": "off",
}
CHOICES = {
    "cruise": ("none", "on", "off"),
    "engine_brake": tuple(can_wake.ENGINE_BRAKE),
    "turn": ("off", "left", "right", "hazard"),
    "airbag": ("off", "stop", "check", "info"),
    "abs": ("off", "on", "silent"),
    "idle": ("off", "01", "02", "04"),   # J1587 PID 71 idle shutdown timer status: each bit = white i + LCD text   # silent: no PID 49 at all, as at power-up (lamp on until PID 49 is heard)
}
LIMITS = {"rpm": (0, 3000), "kmh": (0, 160), "coolant_c": (-40, 210), "oil_kpa": (0, 1000), "def_pct": (0, 100)}
AIRBAG = {"off": 0xC0, "stop": 0xC1, "check": 0xC4, "info": 0xD0}   # MID 232 PID 44
TURN_FIELD = {"off": 0x00, "left": 0x04, "right": 0x10, "hazard": 0x14}  # FF25 byte 1, normal flash


def clean(state, update):
    """state with the known keys of update applied, clamped and typed."""
    out = dict(state)
    for key, value in update.items():
        if key not in DEFAULTS:
            continue
        default = DEFAULTS[key]
        if isinstance(default, bool):
            out[key] = bool(value)
        elif key in CHOICES:
            if str(value).lower() in CHOICES[key]:
                out[key] = str(value).lower()
        else:
            lo, hi = LIMITS[key]
            out[key] = min(hi, max(lo, float(value)))
    return out


def can_frames(s):
    """{name: (period s, can.Message)} for the whole simulated truck in state s."""
    frames = {name: (period, msg) for name, period, msg in
              can_wake.heartbeats(VECU, s["rpm"], s["kmh"], 13.8, park=s["park"], engine_brake=s["engine_brake"])}
    frames.update({name: (period, msg) for name, period, msg in telltale_step.engine_fill()})
    # CCVS1 from the VECU: parking brake and cruise active (byte 4 bits 2-1: 01 = "CC", 00 = "CC off").
    ccvs = bytearray(frames["CCVS1"][1].data)
    ccvs[3] = {"none": 0xFF, "on": 0x01, "off": 0x00}[s["cruise"]]
    frames["CCVS1"] = (0.1, build_message(0xFEF1, VECU, bytes(ccvs)))
    frames["ET1"] = (1.0, build_message(0xFEEE, 0x00, bytes([round(s["coolant_c"]) + 40])))
    frames["EFL/P1"] = (0.5, build_message(0xFEEF, 0x00, bytes([0xFF, 0xFF, 0xFF, min(250, round(s["oil_kpa"] / 4))])))
    lamps = (0x40 if s["mil"] else 0) | (0x10 if s["red_stop"] else 0) | (0x04 if s["amber"] else 0) \
        | (0x01 if s["protect"] else 0)
    frames["DM1"] = (1.0, build_message(0xFECA, 0x00, bytes([lamps, 0xFF, 0, 0, 0, 0, 0xFF, 0xFF])))
    frames["DEF"] = (1.0, build_message(0xFE56, 0x00, bytes([round(s["def_pct"] / 0.4)])))
    # Both always sent, with a normal value when off, so the LCD message has something to clear it
    # (stopping the frame left REGEN latched until an A:3 cycle).
    # TRF1 from the transmission: 55 fill = sump temp high (bytes 5-6 oil temp, 0.03125 C/bit -273); off = 80 C.
    frames["TRF1"] = (0.5, build_message(0xFEF8, 0x03, bytes([0x55] * 8) if s["sump_hot"]
                                         else bytes([0xFF, 0xFF, 0xFF, 0xFF]) + round((80 + 273) / 0.03125).to_bytes(2, "little")))
    # DPFC1: 55 fill = "REGEN in Progress" (byte 2 bits 2-1 = 01, regen active); off = 00 (lamps off, not active).
    frames["DPFC1"] = (0.5, build_message(0xFD7C, 0x00, bytes([0x55] * 8) if s["regen"] else bytes(8)))
    turn = TURN_FIELD[s["turn"]] * (2 if s["fast_flash"] else 1)
    frames["FF25"] = (0.1, build_message(0xFF25, LCM, bytes([
        0x03 | turn, 0xC1 if s["high_beam"] else 0xC0, 0xFF, 0xFF, 0xFF, 0xFF,
        0xCD if s["dash_bright"] else 0xCC, 0x7F if s["night"] else 0xFF]), priority=3))   # as the LCM sends it, 0CFF2537
    return frames


def j1708_frames(s):
    """{name: (period s, frame bytes)}: the present frames plus every J1708 lamp, sent on or off.

    A lamp that is on goes out every 0.2 s (telltale_step sends steps every 0.1 s); off every 1 s.
    """
    def j(mid, *data):
        return j1587.make_frame(mid, bytes(data))

    def lamp(on, frame):
        return (0.2 if on else 1.0, frame)
    tcs = (0x01 if s["tcs"] else 0) | (0x04 if s["traction"] else 0)
    frames = {
        "VECU present": (0.5, j(0x90, 0x2C, 0xC0)),
        "engine present": (0.5, j(0x80, 0x2C, 0xC0)),
        "airbag": (0.5, j(0xE8, 0x2C, AIRBAG[s["airbag"]])),
        "P": lamp(s["park"], j(0x90, 0x46, 0x80 if s["park"] else 0x00)),
        "idle": lamp(s["idle"] != "off", j(0x90, 0x47, 0x00 if s["idle"] == "off" else int(s["idle"], 16))),
        # PID 151 (two-byte PID): byte 1 bits 2-1 = 01 is the TCS lamp, but only with another bit set
        # (01 01 works, 01 00 doesn't; 2026-12-16 abs_bits). 04 = white i + "Traction".
        "TCS": lamp(s["tcs"] or s["traction"], j(0x88, 0x97, (0x01 if s["tcs"] else 0) | (0x04 if s["traction"] else 0),
                                                 0x01 if s["tcs"] else 0x00)),
        # PID 209 (variable length, count 02): byte 1 bits 2-1 = 01, again with another bit set (02 01 01).
        "trailer ABS": lamp(s["trailer_abs"], j(0x88, 0xD1, 0x02, *((0x01, 0x01) if s["trailer_abs"] else (0x00, 0x00)))),
        "glow plug": lamp(s["glow"], j(0x80, 0x2D, 0x01 if s["glow"] else 0x00)),
        "water in fuel": lamp(s["water_in_fuel"], j(0x80, 0x61, 0x80 if s["water_in_fuel"] else 0x00)),
        "retarder temp": lamp(s["retarder_hot"], j(0x82, 0x78, 0xAA if s["retarder_hot"] else 0x64)),
    }
    if s["abs"] != "silent":
        frames["ABS"] = (0.5, j(0x88, 0x31, 0x01 if s["abs"] == "on" else 0x00))
    return frames


class Truck:
    """Holds the panel state and keeps the CAN and J1708 senders in step with it."""

    def __init__(self, can_sender, j_sender, state=None):
        self.lock = threading.RLock()   # also what CanWatchdog takes while it swaps self.can
        self.can = can_sender
        self.j = j_sender
        self.state = dict(state or DEFAULTS)
        self._can, self._j = {}, {}
        self.apply({})

    def apply(self, update):
        with self.lock:
            self.state = clean(self.state, update)
            self._sync(self.can, self._can, can_frames(self.state), lambda m: bytes(m.data) + m.arbitration_id.to_bytes(4, "big"))
            if self.j:
                self._sync(self.j, self._j, j1708_frames(self.state), bytes)
            return dict(self.state)

    @staticmethod
    def _sync(sender, current, wanted, key):
        for name in [n for n in current if n not in wanted]:
            sender.remove(name)
            del current[name]
        for name, (period, frame) in wanted.items():
            if name not in current or key(current[name][1]) != key(frame) or current[name][0] != period:
                sender.set(name, period, frame)
                current[name] = (period, frame)


def make_handler(truck, key_gate, has_j1708):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _status(self):
            return {"state": truck.state, "cluster_awake": key_gate.awake(), "j1708": has_j1708,
                    "choices": CHOICES, "limits": LIMITS}

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                with open(PAGE, "rb") as f:
                    self._send(200, f.read(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._send(200, self._status())
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path not in ("/api/state", "/api/reset"):
                self._send(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", 0))
                update = json.loads(self.rfile.read(length) or b"{}") if self.path == "/api/state" else DEFAULTS
                truck.apply(update)
            except (ValueError, TypeError) as exc:
                self._send(400, {"error": str(exc)})
                return
            self._send(200, self._status())

    return Handler


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    canbus.add_bus_args(ap)
    ap.add_argument("--port", help="ESP32 J1708 bridge serial port, e.g. COM11 (leave out for CAN only)")
    ap.add_argument("--http-port", type=int, default=8080, help="web page port (default 8080)")
    ap.add_argument("--host", default="127.0.0.1", help="address to serve on (default this PC only)")
    args = ap.parse_args()

    bus = canbus.open_bus(args)
    key_gate = telltale_step.KeyGate(bus)
    port = j_sender = None
    if args.port:
        import serial
        port = serial.serial_for_url(args.port, 9600, timeout=0.004)
        j_sender = telltale_step.J1708Sender(port)
    truck = Truck(can_wake.CanSender(key_gate, []), j_sender)
    gate_box = {"gate": key_gate}

    def new_gate(b):   # the watchdog may reopen the bus; the page reads awake() from the newest gate
        gate_box["gate"] = telltale_step.KeyGate(b)
        return gate_box["gate"]

    watchdog = telltale_step.CanWatchdog(args, truck, bus, key_gate=new_gate)

    class Gate:
        def awake(self):
            return gate_box["gate"].awake()

    server = ThreadingHTTPServer((args.host, args.http_port), make_handler(truck, Gate(), bool(j_sender)))
    url = f"http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.http_port}"
    print(f"Test panel on {url}  (Ctrl+C stops)")
    print("Heartbeat on; CAN goes out while the cluster is heard." + ("" if j_sender else " No --port: J1708 lamps off."))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
        watchdog.close()
        if j_sender:
            j_sender.close()
            port.close()


if __name__ == "__main__":
    main()
