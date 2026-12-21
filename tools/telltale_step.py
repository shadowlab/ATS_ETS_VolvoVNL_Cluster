"""Step through telltale tests by hand: send one test at a time, type what you see.

    python telltale_step.py --interface gs_usb --channel 0 --port COM11 --plan clear

Runs the engine heartbeat (as can_wake.py) and the VECU and airbag ECU
present frames `90 2C C0` and `E8 2C C0`, the engine's `80 2C C0` and ABS lamp off `88 31 00`, the whole time, so nothing else may hold the CANable. Each step of
the plan is sent (CAN every 0.1 s, J1708 every 0.1 s unless the step says
otherwise) until you press Enter. Type what changed on the cluster first, or
just Enter for "nothing". At the prompt:

    <text> Enter   note it, go to the next step
    Enter          nothing changed, next step
    r              send this step again from the start
    p              pause: stop this step's frames (heartbeat keeps going) until
                   Enter, e.g. to cycle A:3 cleanly; then the step runs again
    w              restart the CAN heartbeat now (it also restarts by itself
                   when CAN stops or the cluster goes quiet, e.g. after a reboot)
    b              back one step
    q              stop (the run resumes at the first unanswered step)

Answers go to telltales/<plan>.csv. Run the same command again to resume.
The cluster's J1708 output is logged next to it (<plan>_j1708.csv).

A plan is a text file (built-in ones are in tools/telltale_plans/), one step
per line:

    label | J 90 46 FF | C FECA:00:40 FF 64 00 01 01 FF FF @1

J is a J1708 frame (MID then data, hex, checksum added). C is a CAN frame
PGN:SA:DATA; PGN and SA may be lists and ranges (FF00-FF3F:00,03,0B:55) to
send every combination at once, spread over the period. PGN/3 sends at priority 3
(default 6; the real VECU sends FF02, FF2B and FF3C at 3, IDs 0CFFxx11). A PDU1 PGN (below F000) with a
nonzero low byte goes to that address (0103 = TC1 to 03, EF17 = to 17); with 00 it goes to FF. @seconds sets the period. A step frame with the same
MID+PID, or the same PGN+SA, as a background frame replaces it during the step.

    after: J 90 46 00          frames sent for --after seconds (or one full round) after each step
                               (to clear a lamp); "after:" alone turns it off
    say: text                  printed when the run reaches that line
"""

import argparse
import csv
import os
import threading
import time

import can_wake
import can_send
import canbus
import j1587
import j1939

PLAN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telltale_plans")
VECU_PRESENT = "J 90 2C C0 @0.5"     # MID 144 PID 44: clears SID 201 (VECU lost), see messages.md
SRS_PRESENT = "J E8 2C C0 @0.5"      # MID 232 PID 44: clears SID 235 (airbag ECU lost)
ENGINE_PRESENT = "J 80 2C C0 @0.5"   # MID 128 PID 44: clears SID 200 ("J1939 Communication Error")
ABS_OFF = "J 88 31 00 @0.5"          # MID 136 PID 49: ABS lamp off (on from power-up until PID 49 is heard)
J1708_SPACING = 0.03
# Engine (SA 00) FExx PGNs that std_groups sends. Once the cluster has seen them, it expects them after every
# key-on and sets SID 200 FMI 9 about 18 s in if they're missing (A:3 off doesn't clear what it learned).
# Sent with all bytes FF (not available) so they carry no values; a step on the same PGN+SA replaces them.
ENGINE_FILL_PGNS = "FEC0-FEC9,FECC-FEED,FEF0-FEFF"


def engine_fill():
    return [(f"ENG {pgn:04X}", 1.0, can_wake.build_message(pgn, 0x00, bytes([0xFF] * 8)))
            for pgn in hex_list(ENGINE_FILL_PGNS)]


class Frame:
    """One periodic frame of a step: J1708 (bytes) or CAN (list of can.Message)."""

    def __init__(self, kind, key, payload, period, text):
        self.kind, self.key, self.payload, self.period, self.text = kind, key, payload, period, text


def parse_frame(text, default_period=0.1):
    text = text.strip()
    period = default_period
    if "@" in text:
        text, p = text.rsplit("@", 1)
        period = float(p)
        text = text.strip()
    kind, _, body = text.partition(" ")
    kind = kind.upper()
    if kind == "J":
        raw = bytes(int(b, 16) for b in body.split())
        if len(raw) < 2:
            raise ValueError(f"J1708 frame needs a MID and a PID: {text!r}")
        return Frame("J", ("J", raw[0], raw[1]), j1587.make_frame(raw[0], raw[1:]), period, text)
    if kind == "C":
        try:
            pgn_text, sa_text, data = body.strip().split(":", 2)
            pgn_text, _, prio_text = pgn_text.partition("/")
            priority = int(prio_text) if prio_text else 6
            if not 0 <= priority <= 7:
                raise ValueError
            pgns = hex_list(pgn_text)
            sas = [sa for sa in hex_list(sa_text) if sa not in (can_wake.CLUSTER_SA, 0xFE, 0xFF)]
            payload = can_send.parse_hex(data)
        except ValueError:
            raise ValueError(f"expected PGN[/priority]:SA:DATA in hex (PGN and SA may be lists and ranges), got {text!r}")
        # PDU1 PGN (PF below F0) with a nonzero low byte: that byte is the destination (0103 = TC1 to SA 03).
        msgs = [can_wake.build_message(pgn, sa, payload, da=pdu1_dest(pgn), priority=priority)
                for pgn in pgns for sa in sas]
        if not msgs:
            raise ValueError(f"no frames in {text!r}")
        return Frame("C", ("C", tuple(pgns), tuple(sas)), msgs, period, text)
    raise ValueError(f"frame must start with J or C: {text!r}")


def pdu1_dest(pgn):
    """Destination for a PDU1 PGN written with its DA in the low byte (EF17 = to 17); global otherwise."""
    if (pgn >> 8) & 0xFF < 0xF0 and pgn & 0xFF:
        return pgn & 0xFF
    return j1939.GLOBAL


def hex_list(text):
    """'FF00-FF3F,FF50' or '00,03,0B' or '01-FD' into a list of ints, in order."""
    out = []
    for item in text.replace(" ", "").split(","):
        if "-" in item:
            lo, hi = (int(x, 16) for x in item.split("-"))
            out += range(lo, hi + 1)
        elif item:
            out.append(int(item, 16))
    return out


def parse_plan(lines):
    """Steps as dicts: label, frames, after (frames), say (text shown before the step)."""
    steps, after, say = [], [], []
    for n, line in enumerate(lines, 1):
        line = line.split("#", 1)[0].strip() if not line.lstrip().startswith("say:") else line.strip()
        if not line:
            continue
        try:
            if line.startswith("after:"):
                rest = line[len("after:"):].strip()
                after = [parse_frame(t) for t in rest.split("|") if t.strip()] if rest else []
            elif line.startswith("say:"):
                say.append(line[len("say:"):].strip())
            else:
                label, *frames = [p.strip() for p in line.split("|")]
                steps.append({"label": label, "frames": [parse_frame(f) for f in frames if f],
                              "after": after, "say": say})
                say = []
        except Exception as exc:  # noqa: BLE001 - report the line, whatever went wrong
            raise ValueError(f"plan line {n}: {exc}") from exc
    return steps


def load_plan(name):
    path = name if os.path.exists(name) else os.path.join(PLAN_DIR, name + ".txt")
    with open(path, encoding="utf-8") as f:
        return os.path.splitext(os.path.basename(path))[0], parse_plan(f.readlines())


def heartbeat_keys(frames):
    """Background CAN frames by (PGN, SA), for replacing one during a step."""
    out = {}
    for name, period, msg in frames:
        _, pgn, sa, _ = j1939.parse_id(msg.arbitration_id)
        out[(pgn, sa)] = name
    return out


class J1708Sender:
    """Writes periodic J1708 frames to the bridge and logs what the cluster sends."""

    def __init__(self, port, log_path=None, gap=0.004):
        self.port = port
        self.lock = threading.Lock()
        self.frames = {}      # name -> (period, frame)
        self.sched = can_wake.Scheduler([], time.monotonic())
        self.gap = gap
        self.log = None
        if log_path:
            new = not os.path.exists(log_path)
            self.log_file = open(log_path, "a", newline="")
            self.log = csv.writer(self.log_file)
            if new:
                self.log.writerow(["time", "step", "frame", "decoded"])
        self.step = ""
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def set(self, name, period, frame):
        with self.lock:
            self.frames[name] = (period, frame)
            self.sched.entries = [e for e in self.sched.entries if e[0] != name]
            self.sched.entries.append([name, time.monotonic(), period, frame])

    def remove(self, name):
        with self.lock:
            self.frames.pop(name, None)
            self.sched.entries = [e for e in self.sched.entries if e[0] != name]

    def _run(self):
        chunk, last = bytearray(), time.time()
        while self.running:
            with self.lock:
                due = self.sched.due(time.monotonic()) if self.sched.entries else []
            for frame in due:
                self.port.write(frame)
                time.sleep(J1708_SPACING)
            data = self.port.read(256)
            if data:
                chunk += data
                last = time.time()
            elif chunk and time.time() - last >= self.gap:
                if self.log:
                    for frame in j1587.split_frames(bytes(chunk)) or [bytes(chunk)]:
                        self.log.writerow([f"{time.time():.3f}", self.step, frame.hex(" "),
                                           j1587.describe(frame) if j1587.is_valid(frame) else "BAD"])
                    self.log_file.flush()
                chunk.clear()

    def close(self):
        self.running = False
        self.thread.join(timeout=1)
        if self.log:
            self.log_file.close()


class Runner:
    def __init__(self, can_sender, j_sender, heartbeat, background):
        self.lock = threading.RLock()   # held by CanWatchdog while it swaps self.can
        self.can = can_sender
        self.j = j_sender
        self.hb_by_key = heartbeat_keys(heartbeat)
        self.hb = {name: (period, msg) for name, period, msg in heartbeat}
        self.background = background
        self.active = []

    def _start(self, frames, tag):
        with self.lock:
            self._start_locked(frames, tag)

    def _start_locked(self, frames, tag):
        by_period = {}   # all CAN frames of a step with the same period are spread together, not line by line
        for i, f in enumerate(frames):
            if f.kind == "J":
                for b in self.background:
                    if b.key == f.key:
                        self.j.remove("bg " + b.text)
                self.j.set(f"{tag} {i}", f.period, f.payload)
            else:
                for m in f.payload:
                    _, pgn, sa, _ = j1939.parse_id(m.arbitration_id)
                    name = self.hb_by_key.get((pgn, sa))
                    if name:
                        self.can.remove(name)
                names = [f"{tag} {i}.{k}" for k in range(len(f.payload))]
                for name, m in zip(names, f.payload):
                    self.can.set(name, f.period, m)
                by_period.setdefault(f.period, []).extend(names)
            self.active.append((f, tag, i))
        for period, names in by_period.items():
            self._spread(names, period)

    def _spread(self, names, period):
        """Spread many frames of one period evenly over it, so the adapter never gets a burst of hundreds."""
        if len(names) < 8:
            return
        now = time.monotonic()
        slot = {name: n for n, name in enumerate(names)}
        with self.can.lock:
            for entry in self.can.sched.entries:
                if entry[0] in slot:
                    entry[1] = now + period * slot[entry[0]] / len(names)

    def stop(self):
        with self.lock:
            self._stop_locked()

    def _stop_locked(self):
        for f, tag, i in self.active:
            if f.kind == "J":
                self.j.remove(f"{tag} {i}")
                for b in self.background:
                    if b.key == f.key:
                        self.j.set("bg " + b.text, b.period, b.payload)
            else:
                for k, m in enumerate(f.payload):
                    self.can.remove(f"{tag} {i}.{k}")
                for m in f.payload:
                    _, pgn, sa, _ = j1939.parse_id(m.arbitration_id)
                    name = self.hb_by_key.get((pgn, sa))
                    if name:
                        self.can.set(name, *self.hb[name])
        self.active = []

    def step(self, frames):
        self.stop()
        self._start(frames, "step")

    def after(self, frames, seconds):
        self.stop()
        if frames and seconds > 0:
            self._start(frames, "after")
            # A long clear list takes a while to write once (about 30 ms a frame), so wait for one full round.
            time.sleep(max(seconds, len([f for f in frames if f.kind == "J"]) * J1708_SPACING + 0.5))
            self.stop()


class KeyGate:
    """Wraps the CAN bus so our frames only go out while the cluster is awake, like ECUs on a key.

    With A:3 off nothing ACKs, so the adapter would queue and retry frames and
    the sender would stall; the cluster then wakes to a burst and a gap in the
    engine data and logs SID 200 FMI 9 (J1939 Communication Error). Here sends
    are dropped once the cluster has been silent for `off_after` seconds and
    start again with the first frame it sends.
    """

    def __init__(self, bus, off_after=1.0):
        self.bus = bus
        self.off_after = off_after
        self.last_heard = time.monotonic()

    def awake(self):
        return time.monotonic() - self.last_heard < self.off_after

    def send(self, msg, timeout=None):
        if self.awake():
            self.bus.send(msg)

    def recv(self, timeout=None):
        msg = self.bus.recv(timeout=timeout)
        if msg is not None and msg.is_rx and not msg.is_error_frame and msg.arbitration_id & 0xFF == can_wake.CLUSTER_SA:
            self.last_heard = time.monotonic()
        return msg


class CanWatchdog:
    """Restarts all CAN sending when it stops, e.g. after the cluster reboots.

    Every `check` seconds: if the sender thread died, or the cluster is talking
    but nothing of ours has gone out for two checks in a row, the CAN
    controller is restarted on the open handle (reopened only if that fails,
    retrying until it opens) and every frame that was being sent, heartbeat
    and step, starts again. A silent cluster (A:3 off, rebooting) is only
    reported: restarting then would leave a gap in the heartbeat just as the
    cluster wakes, and it logs SID 200 (J1939 Communication Error).
    """

    def __init__(self, args, runner, bus, check=2.0, log=print, key_gate=None):
        self.args, self.runner, self.bus = args, runner, bus
        self.key_gate = key_gate or KeyGate
        self.check, self.log = check, log
        self.stuck = 0
        self.quiet = False
        self.restarts = 0
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            time.sleep(self.check)
            if not self.running:
                break
            sender = self.runner.can
            sent, errors, heard, last = sender.stats()
            reason = None
            if heard == 0 and not self.quiet:
                self.log("\n[CAN] cluster quiet (A:3 off or rebooting?); heartbeat keeps going")
            elif heard and self.quiet:
                self.log("\n[CAN] cluster talking again")
            self.quiet = heard == 0
            with sender.lock:
                has_frames = bool(sender.frames)
            self.stuck = self.stuck + 1 if (sent == 0 and heard and has_frames) else 0
            if not sender.thread.is_alive():
                reason = "CAN sender stopped"
            elif self.stuck >= 2:
                reason = f"cluster is talking but nothing of ours goes out ({errors} send errors{': ' + last if last else ''})"
            if reason:
                self.restart(reason)

    def restart(self, reason):
        self.log(f"\n[CAN] {reason}: reopening the CANable and restarting the heartbeat")
        with self.runner.lock:
            old = self.runner.can
            with old.lock:
                frames = [(name, period, msg) for name, (period, msg) in old.frames.items()]
            old.running = False
            old.thread.join(timeout=1)
            if not self._restart_controller():
                self._reopen()
            self.runner.can = can_wake.CanSender(self.key_gate(self.bus), frames)
        self.stuck = 0
        self.restarts += 1
        self.log("[CAN] heartbeat running again  (seen> prompt still waiting)")

    def _restart_controller(self):
        """Stop and start the CAN controller on the open handle (clears bus-off). False if that fails."""
        if not hasattr(self.bus, "vnl_timing"):      # not gs_usb: nothing to restart
            return True
        try:
            canbus.set_gs_usb_mode(self.bus)
            return True
        except Exception as exc:  # noqa: BLE001 - any USB failure: fall back to a reopen
            self.log(f"[CAN] controller restart failed ({type(exc).__name__}: {exc}); reopening")
            return False

    def _reopen(self):
        canbus.close_bus(self.bus)
        try:   # WinUSB allows one handle per device: let go of ours before opening again
            import usb.util
            usb.util.dispose_resources(self.bus.gs_usb.gs_usb)
        except Exception:  # noqa: BLE001 - not gs_usb, or already gone
            pass
        tries = 0
        while self.running:
            time.sleep(1)
            tries += 1
            try:
                self.bus = canbus.open_bus(self.args)
                return
            except Exception as exc:  # noqa: BLE001 - any open failure: keep trying
                if tries in (1, 5) or tries % 15 == 0:
                    self.log(f"[CAN] reopen failed ({type(exc).__name__}: {exc}); unplug and replug the CANable")

    def close(self):
        self.running = False
        self.thread.join(timeout=self.check + 1)
        self.runner.can.close()
        canbus.close_bus(self.bus)


def read_answers(path):
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row["step"]: row for row in csv.DictReader(f)}


def write_answer(path, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["time", "step", "frames", "seen"])
        if new:
            w.writeheader()
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    canbus.add_bus_args(ap)
    ap.add_argument("--port", required=True, help="ESP32 J1708 bridge serial port, e.g. COM11")
    ap.add_argument("--plan", required=True, help="built-in plan name (tools/telltale_plans) or a plan file")
    ap.add_argument("--out", default="telltales", help="folder for answers and logs (default telltales)")
    ap.add_argument("--after", type=float, default=1.5, help="seconds to send a plan's after: frames (default 1.5)")
    ap.add_argument("--rpm", type=float, default=0, help="heartbeat engine speed (default 0)")
    ap.add_argument("--vecu", default="11", help="heartbeat VECU source address, hex (default 11, the real VECU)")
    ap.add_argument("--park", action="store_true", help="heartbeat CCVS1 with the parking brake set")
    ap.add_argument("--no-vecu-present", action="store_true", help="don't send 90 2C C0, E8 2C C0, 80 2C C0 and 88 31 00 in the background")
    ap.add_argument("--no-engine-fill", action="store_true",
                    help="don't send the engine's FEC0-FEFF PGNs (all FF) in the heartbeat")
    ap.add_argument("--no-heartbeat", action="store_true",
                    help="send no CAN of our own except the plan's steps (for CAN3, A:10/A:22, where the cluster only "
                         "sends TD once a second); J1708 background frames still go out")
    ap.add_argument("--start", type=int, help="start at this step number (1 = first), ignoring earlier answers")
    args = ap.parse_args()

    try:
        plan_name, steps = load_plan(args.plan)
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    if not steps:
        ap.error("the plan has no steps")
    os.makedirs(args.out, exist_ok=True)
    answers_path = os.path.join(args.out, plan_name + ".csv")
    answers = read_answers(answers_path)

    import serial  # here so the plan parser can be tested without pyserial

    heartbeat = can_wake.heartbeats(int(args.vecu, 16), args.rpm, 0, 13.8)
    if args.park:
        heartbeat = [(n, p, can_wake.build_message(0xFEF1, int(args.vecu, 16), bytes([0xF7, 0, 0])))
                     if n == "CCVS1" else (n, p, m) for n, p, m in heartbeat]
    if not args.no_engine_fill:
        heartbeat = heartbeat + engine_fill()
    if args.no_heartbeat:
        heartbeat = []
    # On CAN3 the cluster talks once a second, so wait longer before deciding it is off.
    key_gate = (lambda b: KeyGate(b, off_after=3.0)) if args.no_heartbeat else KeyGate
    background = [] if args.no_vecu_present else [parse_frame(VECU_PRESENT), parse_frame(SRS_PRESENT), parse_frame(ENGINE_PRESENT),
                                                 parse_frame(ABS_OFF)]

    bus = canbus.open_bus(args)
    port = serial.serial_for_url(args.port, 9600, timeout=0.004)
    can_sender = can_wake.CanSender(key_gate(bus), heartbeat)
    j_sender = J1708Sender(port, os.path.join(args.out, plan_name + "_j1708.csv"))
    for b in background:
        j_sender.set("bg " + b.text, b.period, b.payload)
    runner = Runner(can_sender, j_sender, heartbeat, background)
    runner._spread([n for n, _, _ in heartbeat if n.startswith("ENG ")], 1.0)

    if args.no_heartbeat:
        print("No CAN heartbeat: only the plan's CAN frames go out (CAN3 mode).")
    else:
        print(f"Heartbeat on (rpm {args.rpm:g}, VECU {args.vecu}"
              f"{', parked' if args.park else ''}{'' if args.no_engine_fill else ', engine FEC0-FEFF fill FF'}).")
    print(f"Plan {plan_name}: {len(steps)} steps."
          f"{'' if args.no_vecu_present else ' J1708 90 2C C0, E8 2C C0, 80 2C C0 and 88 31 00 every 0.5 s.'}")
    print(f"Answers: {answers_path}")
    time.sleep(2)
    sent, errors, heard, last = can_sender.stats()
    if heard == 0:
        print("WARNING: nothing heard from the cluster on CAN. Power it, or replug the CANable.")
    watchdog = CanWatchdog(args, runner, bus, key_gate=key_gate)

    i = (args.start - 1) if args.start else next(
        (n for n, s in enumerate(steps) if f"{n + 1} {s['label']}" not in answers), len(steps))
    if i >= len(steps):
        print("Every step already has an answer. Use --start N to redo one, or delete the CSV.")
    try:
        while 0 <= i < len(steps):
            s = steps[i]
            for line in s["say"]:
                print(f"\n>>> {line}")
            key = f"{i + 1} {s['label']}"
            frames_text = " | ".join(f.text for f in s["frames"])
            print(f"\n[{i + 1}/{len(steps)}] {s['label']}:  {frames_text}")
            j_sender.step = key
            runner.step(s["frames"])
            seen = input("  seen> ").strip()
            j_sender.step = ""
            if seen.lower() == "q":
                break
            if seen.lower() == "p":
                runner.stop()
                try:
                    input("  paused: heartbeat and background only. Cycle A:3 now if needed, Enter to send this step again> ")
                except EOFError:
                    pass
                continue
            if seen.lower() == "w":
                watchdog.restart("asked for at the prompt")
                continue
            if seen.lower() == "r":
                runner.stop()
                time.sleep(0.5)
                continue
            if seen.lower() == "b":
                runner.after(s["after"], args.after)
                i = max(0, i - 1)
                continue
            runner.after(s["after"], args.after)
            write_answer(answers_path, {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "step": key,
                                        "frames": frames_text, "seen": seen or "nothing"})
            i += 1
        if i >= len(steps):
            print("\nPlan done.")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        runner.stop()
        j_sender.close()
        watchdog.close()
        port.close()
        print(f"Answers in {answers_path}")


if __name__ == "__main__":
    main()
