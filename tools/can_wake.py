"""Play a simulated truck to the cluster: key-on, then engine and VECU heartbeats.

    python can_wake.py --interface gs_usb --channel 0 --rpm 1000 --kmh 80

Starts with the key off (nothing sent) for --off seconds, then sends all the
frames below together, at their usual J1939 rates. With several --vecu
addresses it tries each for --dwell seconds and loops, so one run with
j1708_listen.py logging alongside shows which address clears the cluster's
SID 201 (VECU lost). --vecu sweep tries every address, 16 at a time
(--group), so a hit narrows the search to one group; then try that group's
range in halves, e.g. --vecu 41-48,49-50. Only one program can open the CANable, which is why this
sends everything from one place, in one loop that also reads (and so drains)
the adapter. A status line every --status seconds shows frames sent, send
errors and frames heard from the cluster. Ctrl+C stops.

--replay vecu_can.csv sends every frame SA --replay-sa (default 11) sent in
an earlier --log, at its logged id and period, so a real VECU's traffic can
be played back without it; --replay-set "FEF1:F3 00 32 ..." changes one PGN.

Which frames the cluster needs is not known yet; this is a test, see
docs/messages.md.
"""

import argparse
import csv
import threading
from collections import Counter
import time

import can

import can_listen
import can_send
import canbus
import j1939
from can_send import build_message

CLUSTER_SA = 0x17


# Never sweep the engine (00, sent separately), the cluster itself, or the null/global addresses.
SKIP_SA = {0x00, CLUSTER_SA, 0xFE, 0xFF}


def parse_vecu(text, group=16):
    """--vecu into a list of turns, each a list of source addresses sent together.

    "27,21,31" is three turns of one address. "01-3F" is one turn with every
    address in that range. "sweep" is 01-FD in groups of `group`. "none" is
    one turn with no VECU frames, for a bench with a real VECU on the bus.
    """
    if text.strip().lower() == "none":
        return [[]]
    turns = []
    for item in text.replace(" ", "").split(","):
        if item.lower() == "sweep":
            pool = [sa for sa in range(0x01, 0xFE) if sa not in SKIP_SA]
            turns += [pool[i:i + group] for i in range(0, len(pool), group)]
        elif "-" in item:
            lo, hi = (int(x, 16) for x in item.split("-"))
            turns.append([sa for sa in range(lo, hi + 1) if sa not in SKIP_SA])
        else:
            turns.append([int(item, 16)])
    if not all(turns):
        raise ValueError(f"no usable address in --vecu {text!r}")
    return turns


def parse_extra(text):
    """--extra "PGN:SA:DATA" into frames. SA may be a range, "00-FD", to send the
    same frame from every address in it at once (skipping the cluster's own)."""
    try:
        pgn, sa, data = text.split(":", 2)
        if "-" in sa:
            lo, hi = (int(x, 16) for x in sa.split("-"))
            sas = [a for a in range(lo, hi + 1) if a not in (CLUSTER_SA, 0xFE, 0xFF)]
        else:
            sas = [int(sa, 16)]
        payload = can_send.parse_hex(data)
        return [can_send.build_message(int(pgn, 16), a, payload) for a in sas]
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected PGN:SA:DATA in hex (SA may be a range like 00-FD), got {text!r}")


def load_replay(path, sa, overrides=()):
    """Frames from SA `sa` in a can_wake/--log CSV, as (name, period s, message).

    Each CAN id is sent with its most common payload at its median period, with
    the id (priority, PDU1 destination) exactly as logged. Ids that cycle
    through many payloads (more than 4, like a rotating fault list) are left
    out. overrides are
    "PGN:DATA" strings that replace that PGN's payload, e.g. a speed in CCVS1.
    """
    times, payloads = {}, {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row.get("sa", "").upper() != f"{sa:02X}" or not row.get("data"):
                continue
            can_id = int(row["id"], 16)
            times.setdefault(can_id, []).append(float(row["time"]))
            payloads.setdefault(can_id, Counter())[row["data"]] += 1
    swaps = {}
    for text in overrides:
        try:
            pgn, data = text.split(":", 1)
            swaps[int(pgn, 16)] = can_send.parse_hex(data)
        except ValueError:
            raise argparse.ArgumentTypeError(f"expected PGN:DATA in hex, got {text!r}")
    frames = []
    for can_id, ts in sorted(times.items()):
        if len(payloads[can_id]) > 4:
            continue
        gaps = sorted(b - a for a, b in zip(ts, ts[1:]))
        period = max(0.01, round(gaps[len(gaps) // 2], 2)) if gaps else 1.0
        _, pgn, _, _ = j1939.parse_id(can_id)
        data = swaps.pop(pgn, None)
        if data is None:
            data = bytes.fromhex(payloads[can_id].most_common(1)[0][0].replace(" ", ""))
        data = data + b"\xFF" * (8 - len(data))
        frames.append((f"replay {pgn:04X}", period,
                       can.Message(arbitration_id=can_id, data=data, is_extended_id=True)))
    if swaps:
        raise argparse.ArgumentTypeError(f"--replay-set PGN not in the log: {', '.join(f'{p:04X}' for p in swaps)}")
    if not frames:
        raise argparse.ArgumentTypeError(f"no frames from SA {sa:02X} in {path}")
    return frames


def describe_turn(sas):
    if not sas:
        return "none (real VECU on the bus)"
    if len(sas) == 1:
        return f"SA 0x{sas[0]:02X}"
    return f"{len(sas)} SAs 0x{sas[0]:02X}-0x{sas[-1]:02X}"


def log_row(msg):
    """One --log CSV row: wall-clock time (to line up with j1708_listen --log), id, SA, DA, PGN, name, data."""
    _, pgn, sa, da = j1939.parse_id(msg.arbitration_id)
    return [f"{time.time():.4f}", f"{msg.arbitration_id:08X}", f"{sa:02X}", f"{da:02X}",
            f"{pgn:04X}", j1939.pgn_name(pgn), msg.dlc, bytes(msg.data).hex(" ")]


class SweepAnswers:
    """Reads what the person saw for each --replay-sweep value without stopping the send loop.

    stdin is read in a thread; the main loop polls. Answers go to a CSV
    (byte, value hex, value binary, what was seen), appended so a run can be split.
    """

    def __init__(self, path, stream=None):
        import queue
        import sys
        self._lines = queue.Queue()
        self._file = open(path, "a", newline="")
        self._csv = csv.writer(self._file)
        if self._file.tell() == 0:
            self._csv.writerow(["time", "byte", "value", "bits", "seen"])
        self.waiting = False
        stream = stream or sys.stdin
        threading.Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream):
        for line in stream:
            self._lines.put(line.rstrip("\r\n"))

    def ask(self, label, value):
        print(f"  >> {label} = {value:02X} ({value:08b}): what does the LCD / gear box show? "
              "(Enter = nothing, r = previous value)", flush=True)
        self.waiting = True

    def poll(self):
        try:
            line = self._lines.get_nowait()
        except Exception:
            return None
        self.waiting = False
        return line

    def record(self, label, value, seen):
        self._csv.writerow([time.strftime("%H:%M:%S"), label, f"{value:02X}", f"{value:08b}", seen])
        self._file.flush()

    def close(self):
        self._file.close()


# FF2B byte 2 bits 8-6 (and 01): engine brake level in the LCD's lower area (2026-12-07).
# C0 is what a real VECU sends: nothing shown.
ENGINE_BRAKE = {"none": 0xC0, "off": 0x01, "1": 0x40, "2": 0x60, "3": 0x80, "b": 0xA0}


def heartbeats(vecu, rpm, kmh, volts, park=False, engine_brake="none"):
    """(name, period in s, message) for every frame of one simulated truck.

    park sets the parking brake in CCVS1 (SPN 70 = 01); otherwise it is released.
    engine_brake is a key of ENGINE_BRAKE (FF2B byte 2).

    vecu is one source address or a list of them; the VECU frames go out from each.
    """
    vecus = [vecu] if isinstance(vecu, int) else list(vecu)
    rpm_raw = round(rpm / 0.125)
    speed_raw = round(kmh * 256)
    volts_raw = round(volts / 0.05)
    v = volts_raw.to_bytes(2, "little")
    tag = (lambda sa: "") if len(vecus) == 1 else (lambda sa: f" {sa:02X}")
    vecu_frames = []
    for sa in vecus:
        vecu_frames += [
            # VEP1: battery potential (SPN 168) and keyswitch potential (SPN 158).
            ("VEP1" + tag(sa), 0.1, build_message(0xFEF7, sa, bytes([0xFF] * 4) + v + v)),
            # CCVS1: parking brake (SPN 70, byte 1 bits 4-3: 00 released, 01 set), wheel-based speed.
            ("CCVS1" + tag(sa), 0.1, build_message(0xFEF1, sa, bytes([0xF7 if park else 0xF3])
                                                   + speed_raw.to_bytes(2, "little"))),
            # Volvo VECU FF02: bytes 5-6 road speed, 1/256 km/h. This is what the speedo shows
            # (2026-12-04); the other bytes are as a real VECU 21720493 sends them.
            ("FF02" + tag(sa), 0.01 if len(vecus) == 1 else 0.1, build_message(0xFF02, sa, bytes([0xFC, 0x81, 0x01, 0xFE])
                                                  + speed_raw.to_bytes(2, "little") + bytes([0x00, 0xFF]),
                                                  priority=3)),
        ]
        if len(vecus) == 1:
            # Volvo VECU FF2B, as a real VECU sends it except byte 2 (engine brake level) and byte 5:
            # bits 4-3 = 01 instead of the VECU's 10, which shows "Neutral Secured is not detected".
            vecu_frames.append(("FF2B", 0.05, build_message(
                0xFF2B, sa, bytes([0xC7, ENGINE_BRAKE[engine_brake.lower()], 0xCF, 0xFF, 0xF7, 0xDF, 0xFF, 0xFF]),
                priority=3)))
    return vecu_frames + [
        # EEC1 with real-looking torque fields, as an engine sends it.
        ("EEC1", 0.02, build_message(0xF004, 0x00, bytes([0xF0, 0x7D, 0x83]) + rpm_raw.to_bytes(2, "little")
                                     + bytes([0x00, 0xF0, 0x7D]), priority=3)),
        # ET1: coolant 85 C (offset -40).
        ("ET1", 1.0, build_message(0xFEEE, 0x00, bytes([85 + 40]))),
        # EFL/P1: oil pressure 300 kPa in byte 4 (4 kPa/bit).
        ("EFL/P1", 0.5, build_message(0xFEEF, 0x00, bytes([0xFF, 0xFF, 0xFF, 300 // 4]))),
        # DM1 from the engine: all lamps off, no fault.
        ("DM1", 1.0, build_message(0xFECA, 0x00, bytes([0x00, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF]))),
    ]


class Scheduler:
    """Sends a set of periodic frames from one loop, with no background threads.

    Swapping the frame set (a new VECU address) keeps each frame's timing, so
    the engine frames never pause.
    """

    def __init__(self, frames, now):
        self.entries = []
        self.swap(frames, now)

    def swap(self, frames, now):
        due = {name: next_time for name, next_time, _, _ in self.entries}
        self.entries = [[name, due.get(name, now), period, msg] for name, period, msg in frames]

    def due(self, now):
        """Frames to send now. A frame that fell behind skips ahead instead of bursting."""
        out = []
        for entry in self.entries:
            if now >= entry[1]:
                out.append(entry[3])
                entry[1] += entry[2]
                if entry[1] <= now:
                    entry[1] = now + entry[2]
        return out

    def wait(self, now):
        return max(0.0, min(entry[1] for entry in self.entries) - now)


class CanSender:
    """Owns all CAN traffic for a program that has other work to do (like sweep_watch).

    A background thread sends a named set of periodic frames through a
    Scheduler and reads (drains) the adapter between sends. Frames can be added
    and removed while it runs.
    """

    def __init__(self, bus, frames=(), on_rx=None):
        self.bus = bus
        self.on_rx = on_rx
        self.frames = {name: (period, msg) for name, period, msg in frames}
        self.lock = threading.Lock()
        self.sched = Scheduler(self._list(), time.monotonic())
        self.sent = self.errors = self.heard = 0
        self.last_error = ""
        self.oneshot = []
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _list(self):
        return [(name, period, msg) for name, (period, msg) in self.frames.items()]

    def set(self, name, period, msg):
        with self.lock:
            self.frames.pop(name, None)
            self.sched.swap(self._list(), time.monotonic())   # forget the old timing: send the new frame now
            self.frames[name] = (period, msg)
            self.sched.swap(self._list(), time.monotonic())

    def send_once(self, msg):
        with self.lock:
            self.oneshot.append(msg)

    def remove(self, name):
        with self.lock:
            if self.frames.pop(name, None) is not None:
                self.sched.swap(self._list(), time.monotonic())

    def _run(self):
        while self.running:
            with self.lock:
                now = time.monotonic()
                due = self.oneshot + self.sched.due(now)
                self.oneshot = []
                wait = self.sched.wait(now) if self.sched.entries else 0.05
            for msg in due:
                try:
                    self.bus.send(msg)
                    self.sent += 1
                except can.CanError as exc:
                    self.errors += 1
                    self.last_error = str(exc)
            try:
                msg = self.bus.recv(timeout=max(0.001, min(wait, 0.05)))
                for _ in range(200):
                    if msg is None:
                        break
                    if msg.is_rx and not msg.is_error_frame:
                        if msg.arbitration_id & 0xFF == CLUSTER_SA:
                            self.heard += 1
                        if self.on_rx:
                            self.on_rx(msg)
                    msg = self.bus.recv(timeout=0.001)
            except Exception:
                if not self.running:
                    break
                raise

    def stats(self):
        """(sent, send errors, cluster frames heard, last error) since the last call."""
        out = (self.sent, self.errors, self.heard, self.last_error)
        self.sent = self.errors = self.heard = 0
        self.last_error = ""
        return out

    def close(self):
        self.running = False
        self.thread.join(timeout=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    canbus.add_bus_args(ap)
    ap.add_argument("--vecu", default="11",
                    help="VECU source addresses in hex, comma separated, tried in turn (default 11, the real VECU's). "
                         "A range like 01-0F sends from all of them at once; 'sweep' covers 01-FD in groups; "
                         "'none' sends no VECU frames (a real VECU is on the bus)")
    ap.add_argument("--group", type=int, default=16, help="addresses per turn for --vecu sweep (default 16)")
    ap.add_argument("--dwell", type=float, default=30, help="seconds per VECU address when several are given")
    ap.add_argument("--off", type=float, default=2, help="seconds of silence before key-on")
    ap.add_argument("--rpm", type=float, default=0)
    ap.add_argument("--kmh", type=float, default=0)
    ap.add_argument("--volts", type=float, default=13.8)
    ap.add_argument("--park", action="store_true", help="parking brake set in CCVS1 (default released)")
    ap.add_argument("--engine-brake", default="none", type=str.lower, choices=sorted(ENGINE_BRAKE),
                    help="engine brake level on the LCD via VECU FF2B: none, off, 1, 2, 3, b (default none)")
    ap.add_argument("--extra", action="append", default=[], metavar="PGN:SA:DATA",
                    help="also send this frame (hex, as in can_listen --send) every --extra-period s; repeatable. "
                         "SA may be a range, e.g. FE56:00-FD:7D, to send it from every address at once")
    ap.add_argument("--extra-period", type=float, default=0.1, help="seconds between --extra frames (default 0.1)")
    ap.add_argument("--status", type=float, default=5, help="seconds between status lines (default 5)")
    ap.add_argument("--replay", metavar="CSV", help="also send every frame one source sent in a --log CSV "
                    "(most common payload, logged period and id), e.g. a real VECU's log")
    ap.add_argument("--replay-sa", default="11", help="source address to replay from --replay, hex (default 11, VECU)")
    ap.add_argument("--replay-set", action="append", default=[], metavar="PGN:DATA",
                    help="replace that PGN's payload in the replay, e.g. FEF1:F3 00 32 10 00 FF 00 FF; repeatable")
    ap.add_argument("--replay-skip", default="", metavar="PGN,PGN",
                    help="leave these PGNs out of the replay, e.g. 0000,FF2B, to find which frames are needed")
    ap.add_argument("--replay-sweep", metavar="PGN:BYTE[,PGN:BYTE...]",
                    help="step bytes (1-8) of replayed PGNs through 00-FF, one after another, e.g. FF02:3,FF02:5; "
                         "PGN:* sweeps every byte that isn't FF. Each byte goes back to its logged value when done. "
                         "Press the button when something changes")
    ap.add_argument("--sweep-values", metavar="HEX,HEX",
                    help="with --replay-sweep: send only these values (hex), e.g. 00,20,40,60,80,A0,C0,E0")
    ap.add_argument("--sweep-step", type=float, default=1.0, help="seconds per --replay-sweep value (default 1)")
    ap.add_argument("--sweep-ask", metavar="CSV",
                    help="with --replay-sweep: hold each value until you type what the cluster shows and press "
                         "Enter (empty = nothing changed), saved to this CSV; 'r' repeats the previous value")
    ap.add_argument("--log", help="CSV file to write every frame heard on the bus to (not our own)")
    args = ap.parse_args()
    try:
        turns = parse_vecu(args.vecu, args.group)
        extras = [(f"extra {i + 1}", args.extra_period, msg)
                  for i, text in enumerate(args.extra) for msg in parse_extra(text)]
        if args.replay:
            skip = {f"replay {int(p, 16):04X}" for p in args.replay_skip.replace(" ", "").split(",") if p}
            extras += [f for f in load_replay(args.replay, int(args.replay_sa, 16), args.replay_set)
                       if f[0] not in skip]
        sweeps = []   # (label, message, byte index)
        for item in (args.replay_sweep or "").replace(" ", "").split(","):
            if not item:
                continue
            pgn_text, byte_text = item.split(":")
            msg = next((m for name, _, m in extras if name == f"replay {int(pgn_text, 16):04X}"), None)
            if msg is None:
                raise ValueError(f"--replay-sweep PGN {pgn_text} is not in --replay")
            indexes = [i for i in range(8) if msg.data[i] != 0xFF] if byte_text == "*" else [int(byte_text) - 1]
            for i in indexes:
                if not 0 <= i < 8:
                    raise ValueError(f"--replay-sweep byte must be 1-8, got {item!r}")
                sweeps.append((f"{int(pgn_text, 16):04X}:{i + 1}", msg, i))
        values = [int(v, 16) for v in args.sweep_values.replace(" ", "").split(",") if v] if args.sweep_values \
            else list(range(256))
        if any(not 0 <= v <= 0xFF for v in values):
            raise ValueError("--sweep-values must be hex bytes 00-FF")
        if sweeps:
            print(f"Sweeping {len(sweeps)} bytes, about {len(sweeps) * len(values) * args.sweep_step / 60:.0f} min: "
                  + " ".join(label for label, _, _ in sweeps))
    except (ValueError, argparse.ArgumentTypeError) as exc:
        ap.error(str(exc))
    if len(turns) > 1:
        print(f"{len(turns)} turns of {args.dwell:g} s, about {len(turns) * args.dwell / 60:.0f} min per pass")

    bus = canbus.open_bus(args)
    log_file = open(args.log, "w", newline="") if args.log else None
    log = csv.writer(log_file) if log_file else None
    if log:
        log.writerow(["time", "id", "sa", "da", "pgn", "name", "dlc", "data"])
    sent = errors = heard = 0
    last_error = ""
    try:
        time.sleep(args.off)
        now = time.monotonic()
        sched = None
        turn = -1
        next_switch = now
        next_status = now + args.status
        sweep_index, sweep_value, sweep_orig = 0, -1, None
        next_sweep = now + 2
        answers = SweepAnswers(args.sweep_ask) if args.sweep_ask and sweeps else None
        while True:
            now = time.monotonic()
            if now >= next_switch:
                turn += 1
                vecus = turns[turn % len(turns)]
                frames = heartbeats(vecus, args.rpm, args.kmh, args.volts, park=args.park, engine_brake=args.engine_brake)
                if any(name == "replay FF2B" for name, _, _ in extras):
                    frames = [f for f in frames if f[0] != "FF2B"]   # the replayed (or swept) FF2B wins
                frames += extras
                print(time.strftime("%H:%M:%S"), f"turn {turn % len(turns) + 1}/{len(turns)}: VECU at {describe_turn(vecus)}")
                shown = set()
                for name, period, msg in frames:
                    if len(vecus) > 1 and name[:4] in ("VEP1", "CCVS", "FF02"):
                        continue
                    if name.startswith("extra") and name in shown:
                        continue
                    shown.add(name)
                    count = sum(1 for other, _, _ in frames if other == name)
                    if count > 1:
                        print(f"  {name:7} every {period * 1000:g} ms  from {count} SAs  {bytes(msg.data).hex(' ')}"
                              f"  {j1939.describe(msg.arbitration_id, bytes(msg.data))}")
                        continue
                    print(f"  {name:7} every {period * 1000:g} ms  {msg.arbitration_id:08X}  {bytes(msg.data).hex(' ')}"
                          f"  {j1939.describe(msg.arbitration_id, bytes(msg.data))}")
                if sched is None:
                    sched = Scheduler(frames, now)
                else:
                    sched.swap(frames, now)
                if len(vecus) > 1:
                    print(f"  VEP1, CCVS1 and FF02 every 100 ms from each of {' '.join(f'{sa:02X}' for sa in vecus)}")
                next_switch = now + args.dwell if len(turns) > 1 else float("inf")
            if answers and answers.waiting:
                line = answers.poll()
                if line is not None:
                    if line.strip().lower() == "r":
                        sweep_value -= 2 if sweep_value > 0 else 1   # the step below adds one back
                    else:
                        answers.record(sweeps[sweep_index][0], values[sweep_value], line.strip())
                    next_sweep = now
            if sweep_index < len(sweeps) and now >= next_sweep:
                label, smsg, sbyte = sweeps[sweep_index]
                if sweep_orig is None:
                    sweep_orig = smsg.data[sbyte]
                sweep_value += 1
                if sweep_value >= len(values):
                    smsg.data[sbyte] = sweep_orig
                    print(time.strftime("%H:%M:%S"), f"  sweep {label} done, back to {sweep_orig:02X}", flush=True)
                    sweep_index, sweep_value, sweep_orig = sweep_index + 1, -1, None
                    next_sweep = now + 2
                    if sweep_index == len(sweeps):
                        print(time.strftime("%H:%M:%S"), "  all sweeps done; replay keeps running", flush=True)
                else:
                    smsg.data[sbyte] = values[sweep_value]
                    print(time.strftime("%H:%M:%S"), f"  sweep {label} = {values[sweep_value]:02X}  {bytes(smsg.data).hex(' ')}",
                          flush=True)
                    if log:
                        log.writerow([f"{time.time():.4f}", "SWEEP", "", "", "", label, "", bytes(smsg.data).hex(" ")])
                    if answers:
                        answers.ask(label, values[sweep_value])
                        next_sweep = float("inf")
                    else:
                        next_sweep = now + args.sweep_step
            for msg in sched.due(now):
                try:
                    bus.send(msg)
                    sent += 1
                except can.CanError as exc:
                    errors += 1
                    last_error = str(exc)
            if now >= next_status:
                print(time.strftime("%H:%M:%S"), f"  sent {sent}, send errors {errors}, cluster frames heard {heard}"
                      + (f"  (last error: {last_error})" if last_error else ""))
                if heard == 0:
                    print("  WARNING: nothing heard from the cluster; is it powered? Replug the CANable if this stays")
                sent = errors = heard = 0
                last_error = ""
                next_status = now + args.status
            # Read everything waiting, including the adapter's echoes of our own frames:
            # a candleLight adapter whose echoes are never read runs out of buffers and stops sending.
            # Reading also does the waiting until the next frame is due.
            msg = bus.recv(timeout=max(0.001, min(sched.wait(time.monotonic()), 0.05)))
            for _ in range(200):
                if msg is None:
                    break
                if msg.is_rx and not msg.is_error_frame:
                    if msg.arbitration_id & 0xFF == CLUSTER_SA:
                        heard += 1
                    if log:
                        log.writerow(log_row(msg))
                msg = bus.recv(timeout=0.001)
    except KeyboardInterrupt:
        pass
    finally:
        canbus.close_bus(bus)
        if answers:
            answers.close()
        if log_file:
            log_file.close()


if __name__ == "__main__":
    main()
