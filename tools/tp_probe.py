"""Ask the cluster which multi-frame (J1939 transport protocol) PGNs it will take.

    python tp_probe.py --interface gs_usb --channel 0 --port COM11

For each source address and PGN, sends a TP.CM RTS (EC00) addressed to the
cluster (SA 17), announcing a --size byte message of that PGN, and waits up to
--timeout s for the cluster's answer:

    cts      Clear To Send: the cluster takes this PGN; the data (TP.DT, EB00,
             all --fill bytes) is then sent and the end-of-message ack noted
    abort N  Connection Abort with reason N (it refuses the transfer)
    none     no answer

Unattended: results go to telltales/tp_probe.csv (one row per SA and PGN) and a
summary of every PGN that got an answer is printed at the end. Keep an eye on
the RNDM box and LCD while it runs anyway: each line on screen has the time.

Runs the same background as telltale_step.py: engine heartbeat and FEC0-FEFF
fill, VECU (--vecu) frames, and on J1708 (--port) 90 2C C0, E8 2C C0,
80 2C C0, 88 31 00, so the cluster stays free of communication faults.

--bam sends broadcast (BAM, ECFF/EBFF) messages instead, for watching the dash
by eye: the cluster never answers a BAM.
"""

import argparse
import csv
import os
import queue
import time

import can_wake
import canbus
import j1939
import telltale_step as ts

TP_CM, TP_DT = 0xEC00, 0xEB00
RTS, CTS, EOM_ACK, BAM, ABORT = 0x10, 0x11, 0x13, 0x20, 0xFF
CLUSTER = can_wake.CLUSTER_SA
ABORT_REASONS = {1: "already in a session", 2: "no resources", 3: "timeout", 4: "CTS during transfer",
                 5: "max retransmit", 6: "unexpected data", 7: "bad sequence", 8: "duplicate sequence",
                 9: "message too large", 250: "other", 251: "J1939-71 rule", 252: "J1939-73 rule",
                 253: "J1939-81 rule", 254: "J1939-31 rule"}
DEFAULT_PGNS = "FF00-FFFF,EF00,FE00-FEFF"
SKIP_PF = {0xE8, 0xEA, 0xEB, 0xEC, 0xEE} | set(range(0xD0, 0xE0))   # as gear5: ACK, request, TP, claim, DM/memory


def pgn_list(text):
    """Hex PGNs and ranges; 'PDU1' adds every PDU1 PGN (PF 00-EE) except SKIP_PF."""
    out = []
    for item in text.replace(" ", "").split(","):
        if item.upper() == "PDU1":
            out += [pf << 8 for pf in range(0xEF) if pf not in SKIP_PF]
        elif item:
            out += ts.hex_list(item)
    return out


def packets(size):
    return (size + 6) // 7


def rts(pgn, size):
    return bytes([RTS, size & 0xFF, size >> 8, packets(size), 0xFF, pgn & 0xFF, (pgn >> 8) & 0xFF, pgn >> 16])


def bam(pgn, size):
    return bytes([BAM, size & 0xFF, size >> 8, packets(size), 0xFF, pgn & 0xFF, (pgn >> 8) & 0xFF, pgn >> 16])


def data_packets(size, fill):
    """TP.DT payloads: sequence number, then 7 bytes (padded with FF past the end)."""
    out = []
    for n in range(packets(size)):
        chunk = bytes([fill]) * min(7, size - 7 * n)
        out.append(bytes([n + 1]) + chunk + b"\xFF" * (7 - len(chunk)))
    return out


def describe(data):
    """Short text for a TP.CM frame from the cluster."""
    if data[0] == CTS:
        return "cts"
    if data[0] == EOM_ACK:
        return "eom"
    if data[0] == ABORT:
        return f"abort {data[1]} ({ABORT_REASONS.get(data[1], '?')})"
    return f"cm {data.hex(' ')}"


class Probe:
    """One RTS/CTS transfer at a time; answers come in through on_rx (the CanSender thread)."""

    def __init__(self, sender, timeout=0.3, fill=0x00):
        self.sender, self.timeout, self.fill = sender, timeout, fill
        self.answers = queue.Queue()

    def on_rx(self, msg):
        _, pgn, sa, da = j1939.parse_id(msg.arbitration_id)
        if sa == CLUSTER and pgn == TP_CM:
            self.answers.put((da, bytes(msg.data)))

    def _wait(self, our_sa, wait):
        end = time.monotonic() + wait
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return None
            try:
                da, data = self.answers.get(timeout=left)
            except queue.Empty:
                return None
            if da == our_sa:
                return data

    def send(self, pgn, sa, data, da=CLUSTER):
        self.sender.send_once(can_wake.build_message(pgn, sa, data, da=da, priority=7))

    def transfer(self, sa, pgn, size):
        """RTS, then the data if the cluster says CTS. Returns the outcome text."""
        while not self.answers.empty():
            self.answers.get_nowait()
        self.send(TP_CM, sa, rts(pgn, size))
        answer = self._wait(sa, self.timeout)
        if answer is None:
            return "none"
        if answer[0] != CTS:
            return describe(answer)
        sent = 0
        pkts = data_packets(size, self.fill)
        while answer is not None and answer[0] == CTS:
            count, first = answer[1], answer[2]
            if count == 0:                      # hold: wait for the next CTS
                answer = self._wait(sa, 1.05)
                continue
            for n in range(first - 1, min(first - 1 + count, len(pkts))):
                self.send(TP_DT, sa, pkts[n])
                sent += 1
                time.sleep(0.01)
            answer = self._wait(sa, 1.25)
        if answer is None:
            return f"cts, sent {sent}, no end ack"
        return f"cts, sent {sent}, {describe(answer)}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    canbus.add_bus_args(ap)
    ap.add_argument("--port", help="ESP32 J1708 bridge serial port, e.g. COM11 (for the J1708 present frames)")
    ap.add_argument("--sa", default="03,05,06", help="our source addresses, hex (default 03,05,06)")
    ap.add_argument("--pgns", default=DEFAULT_PGNS,
                    help=f"hex PGNs and ranges, PDU1 = every PDU1 PGN (default {DEFAULT_PGNS})")
    ap.add_argument("--size", type=int, default=16, help="announced message size in bytes, 9-1785 (default 16)")
    ap.add_argument("--fill", default="00", help="data byte, hex (default 00)")
    ap.add_argument("--timeout", type=float, default=0.3, help="seconds to wait for an answer to an RTS (default 0.3)")
    ap.add_argument("--bam", action="store_true", help="send broadcasts (BAM) instead, --hold s per PGN, and watch the dash")
    ap.add_argument("--hold", type=float, default=0.5, help="with --bam: seconds per PGN (default 0.5)")
    ap.add_argument("--vecu", default="11", help="heartbeat VECU source address, hex (default 11)")
    ap.add_argument("--out", default="telltales", help="folder for the CSV (default telltales)")
    args = ap.parse_args()
    if not 9 <= args.size <= 1785:
        ap.error("--size must be 9-1785")
    sas = ts.hex_list(args.sa)
    pgns = pgn_list(args.pgns)
    fill = int(args.fill, 16)

    heartbeat = can_wake.heartbeats(int(args.vecu, 16), 0, 0, 13.8) + ts.engine_fill()
    bus = canbus.open_bus(args)
    probe = Probe(None, args.timeout, fill)
    sender = can_wake.CanSender(ts.KeyGate(bus), heartbeat, on_rx=probe.on_rx)
    probe.sender = sender
    j_sender = None
    if args.port:
        import serial
        j_sender = ts.J1708Sender(serial.serial_for_url(args.port, 9600, timeout=0.004))
        for text in (ts.VECU_PRESENT, ts.SRS_PRESENT, ts.ENGINE_PRESENT, ts.ABS_OFF):
            f = ts.parse_frame(text)
            j_sender.set(text, f.period, f.payload)

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "tp_bam.csv" if args.bam else "tp_probe.csv")
    new = not os.path.exists(path)
    out = open(path, "a", newline="", encoding="utf-8")
    w = csv.writer(out)
    if new:
        w.writerow(["time", "mode", "sa", "pgn", "size", "fill", "result"])
    print(f"{'BAM' if args.bam else 'RTS'} to the cluster: {len(pgns)} PGNs x SA {args.sa}, {args.size} bytes, fill {args.fill}."
          f" Results: {path}")
    time.sleep(2)
    if sender.stats()[2] == 0:
        print("WARNING: nothing heard from the cluster on CAN. Power it, or replug the CANable.")
    hits = []
    try:
        for pgn in pgns:
            for sa in sas:
                if args.bam:
                    probe.send(TP_CM, sa, bam(pgn, args.size), da=j1939.GLOBAL)
                    for p in data_packets(args.size, fill):
                        time.sleep(0.05)
                        probe.send(TP_DT, sa, p, da=j1939.GLOBAL)
                    result = "sent"
                else:
                    result = probe.transfer(sa, pgn, args.size)
                stamp = time.strftime("%H:%M:%S")
                w.writerow([stamp, "bam" if args.bam else "rts", f"{sa:02X}", f"{pgn:05X}", args.size, args.fill, result])
                if result not in ("none", "sent"):
                    hits.append((sa, pgn, result))
                print(f"{stamp}  SA {sa:02X}  PGN {pgn:05X}  {result}")
            if args.bam:
                time.sleep(max(0.0, args.hold - 0.05 * packets(args.size)))
            out.flush()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        out.close()
        sender.close()
        if j_sender:
            j_sender.close()
        canbus.close_bus(bus)
    if not args.bam:
        print(f"\n{len(hits)} answers:" if hits else "\nNo answers from the cluster to any RTS.")
        for sa, pgn, result in hits:
            print(f"  SA {sa:02X}  PGN {pgn:05X}  {result}")


if __name__ == "__main__":
    main()
