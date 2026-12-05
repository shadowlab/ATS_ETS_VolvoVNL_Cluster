# Sweep plan

No real VN truck to record from, so messages are found by sweeping. J1939 uses
29-bit IDs, so sweep by structure, not blindly. Results go in
[messages.md](messages.md#confirmed-on-the-bench).

Tools: CANable 2.0 (python-can), the ESP32 J1708 bridge on COM11, the
logic analyzer, and in `tools/`: `telltale_step.py` (hand tests, one plan
step at a time), `sweep_watch.py` ([runbook](../tools/README.md#camera-sweep))
and `can_wake.py --replay` / `--replay-sweep` (replay a logged module and
step its bytes). Sweeps run the engine heartbeat (on by default) and a bus
check first, and take `--announce` and the GPIO41 button for lamp changes
(`buttons.csv`). Detection is bus-based (`--camera none`) plus the button.

## Status (2026-12-05)

| Step | State |
|---|---|
| 1. Listen | Done. Cluster is SA 0x17 / MID 140; both buses work both ways |
| 2. Standard J1939 PGNs | Done. Heartbeat moves tach, oil pressure, coolant; FE56 drives DEF; DM1, TRF1, DPFC1, CCVS1 (SA 11) mapped. FC00-FEFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31, 3D: no further lamp |
| 3. CAN proprietary | Blind fills found nothing (FF00-FFFF and EF17/EFFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31, fills 55, AA, FF); FF00-FF02 from SA 00 reboot the cluster. Replaying the real VECU's log and sweeping its bytes found the speedo (FF02 from SA 11) |
| 4. J1708/J1587 | Done. MIDs 128, 144 every PID; group tests on MIDs 130, 136, 142, 146, 216, 223, 232. Lamps found are in messages.md |
| 5. CAN3 | Not needed so far |

Still not found: odometer, gear display, turn signals, high beam, battery
lamp, low-DEF lamp, diff lock lamps. Next: more replay sweeps of the VECU
frames (FF2B byte 2 shows PTO and gear-number messages), and logs with the
VECU's own inputs switched.

## Rules that keep sweeps clean

- Keep the engine heartbeat and the FEC0-FEFF fill running the whole time,
  and `80 2C C0`, `90 2C C0`, `E8 2C C0`, `88 31 00` on J1708
  (`telltale_step.py` does this). Otherwise the cluster sets SID 200, 201 or
  235 and the CHECK box hides real hits.
- Send nothing on CAN while A:3 is off.
- Leave FF00-FF02 from SA 00 out of CAN sweeps.
- Lamps hold their last value; sending `00` clears them, no power cycle.
  Data link faults (SID 200, 201, 235) clear with the frames above plus an
  A:3 cycle (relay).
- Hits on the cluster's own PIDs 0x2C, 0x2F, 0x36 and 0xC3 are its fault
  counts and diagnostic replies, not controls.

## Commands

Hand test of one plan:

    python telltale_step.py --plan <plan> --interface gs_usb --channel 0 --port COM11

Replay a logged VECU and step every non-FF byte of its proprietary frames:

    python can_wake.py --interface gs_usb --channel 0 --vecu none --replay vecu_can.csv --replay-sweep "FF02:*,FF2B:*,FF3C:*"

Check a candidate alone:
`python j1708_listen.py --port COM11 --send "90 46 FF" --send-period 0.1`.
MIDs and PIDs are hex.

## CAN3

CAN3 goes to the radio, LECM and steering wheel module. Skip unless something
on the display needs it; then find its bitrate (250 or 500 kbit/s) and sweep
it the same way.

## Checking without a camera

- `la_capture.py capture` alongside, then `sweep_crosscheck.py --la <csv>`
  lists candidates that changed the cluster's own J1708 output.
- The sweep's own bus watch flags fault-report changes.
