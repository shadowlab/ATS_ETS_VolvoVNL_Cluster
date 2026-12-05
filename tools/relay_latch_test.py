"""Does a key cycle through the USB relay clear a latched lamp?

    python relay_latch_test.py --interface gs_usb --channel 0 --port COM11 --relay COM12

The relay's NC contact feeds A:3 (key switch); A:1 stays on the PSU. The script runs the engine heartbeat and
the VECU/airbag/engine "present" frames (as telltale_step.py) the whole time, so nothing else may hold the
CANable. It then:

  1. sends 90 46 FF (MID 144 PID 70, latches the parking brake lamp) for 3 s; you say if it lit
  2. key cycle with the heartbeat still running; you say if the lamp is still lit
  3. if it is: key cycle again with all traffic stopped while the key is off (as in a real truck)

Answers go to telltales/relay_latch.csv. The verdict says whether a key cycle on A:3 is enough or
A:1 has to go on the relay too.
"""

import argparse
import csv
import os
import time

import can_wake
import canbus
import telltale_step as ts


class Relay:
    """LCUS-1 USB relay (CH340, 9600 baud) wired with its NC contact in the A:3 key-switch feed (A:1 stays
    on the PSU): energized = key off."""
    ON, OFF = bytes.fromhex("A00101A2"), bytes.fromhex("A00100A1")

    def __init__(self, port):
        import serial
        self.s = serial.serial_for_url(port, 9600, timeout=1)
        self.s.write(self.OFF)        # cluster powered

    def cycle(self, off_s):
        self.s.write(self.ON)
        time.sleep(off_s)
        self.s.write(self.OFF)


LATCH = "J 90 46 FF @0.1"


def ask(q):
    while True:
        a = input(f"  {q} [y/n] ").strip().lower()
        if a in ("y", "n"):
            return a == "y"


def key_cycle(relay, off_s, boot_s, pause=None, resume=None):
    print(f"  Key off for {off_s:g} s...", flush=True)
    relay.s.write(relay.ON)
    if pause:
        pause()
    time.sleep(off_s)
    if resume:
        resume()
    relay.s.write(relay.OFF)
    print(f"  Key on. Waiting {boot_s:g} s for the cluster to boot...", flush=True)
    time.sleep(boot_s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    canbus.add_bus_args(ap)
    ap.add_argument("--port", required=True, help="ESP32 J1708 bridge serial port, e.g. COM11")
    ap.add_argument("--relay", required=True, help="LCUS-1 relay serial port")
    ap.add_argument("--off", type=float, default=3, help="seconds the key stays off (default 3)")
    ap.add_argument("--boot", type=float, default=20, help="seconds to let the cluster boot (default 20)")
    ap.add_argument("--vecu", default="27", help="heartbeat VECU source address, hex (default 27)")
    ap.add_argument("--out", default="telltales")
    args = ap.parse_args(argv)

    import serial

    relay = Relay(args.relay)           # key on
    heartbeat = can_wake.heartbeats(int(args.vecu, 16), 0, 0, 13.8)
    background = [ts.parse_frame(t) for t in (ts.VECU_PRESENT, ts.SRS_PRESENT, ts.ENGINE_PRESENT)]
    bus = canbus.open_bus(args)
    port = serial.serial_for_url(args.port, 9600, timeout=0.004)
    can_sender = can_wake.CanSender(bus, heartbeat)
    os.makedirs(args.out, exist_ok=True)
    j = ts.J1708Sender(port, os.path.join(args.out, "relay_latch_j1708.csv"))
    for b in background:
        j.set("bg " + b.text, b.period, b.payload)

    def pause():
        for name, _, _ in heartbeat:
            can_sender.remove(name)
        for b in background:
            j.remove("bg " + b.text)

    def resume():
        for name, period, msg in heartbeat:
            can_sender.set(name, period, msg)
        for b in background:
            j.set("bg " + b.text, b.period, b.payload)

    results = {}
    try:
        print("Heartbeat on. Note which lamps are lit now; let the cluster settle.")
        input("  Enter when ready ")
        latch = ts.parse_frame(LATCH)
        print("Sending 90 46 FF for 3 s...")
        j.set("latch", latch.period, latch.payload)
        time.sleep(3)
        j.remove("latch")
        results["latched"] = ask("Did the parking brake lamp light (and stay lit)?")
        if not results["latched"]:
            print("It has to latch for this test. Check the J1708 bridge (COM port, wiring) and run again.")
            return
        key_cycle(relay, args.off, args.boot)
        results["cleared_heartbeat_on"] = not ask("Is the parking brake lamp still lit?")
        if not results["cleared_heartbeat_on"]:
            print("Again, with all traffic stopped while the key is off:")
            key_cycle(relay, args.off, args.boot, pause, resume)
            results["cleared_traffic_off"] = not ask("Is the parking brake lamp still lit?")
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        relay.s.write(relay.OFF)
        j.close()
        can_sender.close()
        port.close()
        try:
            bus.shutdown()
        except Exception:
            pass

    path = os.path.join(args.out, "relay_latch.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "latched", "cleared_heartbeat_on", "cleared_traffic_off"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), results.get("latched", ""),
                    results.get("cleared_heartbeat_on", ""), results.get("cleared_traffic_off", "")])
    if results.get("cleared_heartbeat_on") or results.get("cleared_traffic_off"):
        print("RESULT: a key cycle on A:3 clears latched lamps.")
    elif "cleared_traffic_off" in results:
        print("RESULT: a key cycle on A:3 does not clear latched lamps. Put A:1 on the relay too "
              "(NC feeding both fuses).")
    print(f"Saved to {path}")


if __name__ == "__main__":
    main()
