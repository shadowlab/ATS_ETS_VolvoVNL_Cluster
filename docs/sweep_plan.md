# Sweep plan

No real VN truck to record from, so messages are found by sweeping and, for
VECU frames, by logging a real VECU and replaying its frames with one byte
swept. Results go in [messages.md](messages.md#confirmed-on-the-bench).

Tools: CANable 2.0 (python-can), the ESP32 J1708 bridge on COM11, the logic
analyzer, and in `tools/`: `telltale_step.py` (hand tests, one plan step at a
time), `can_wake.py --replay-sweep` (VECU frames) and `sweep_watch.py`
([runbook](../tools/README.md#sweeps)). Changes are caught by the bus
watch (the cluster's own CAN/J1708 output) and the GPIO41 button (presses
logged next to the value being sent).

## Status (2026-12-05)

| Step | State |
|---|---|
| 1. Listen | Done. Cluster is SA 0x17 / MID 140; both buses work both ways |
| 2. Standard J1939 PGNs | Done. Heartbeat moves tach, oil pressure, coolant; FE56 drives DEF; DM1, TRF1, DPFC1, CCVS1 (SA 11) mapped. FC00-FEFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31, 3D: no further lamp |
| 3. CAN proprietary | Done, nothing found by blind fills. FF00-FFFF and EF17/EFFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31, fills 55, AA, FF. FF00-FF02 from SA 00 reboot the cluster |
| 4. J1708/J1587 | Done. MIDs 128, 144 every PID; group tests on MIDs 130, 136, 142, 146, 216, 223, 232. Lamps found are in messages.md |
| 5. VECU log + replay sweep | Real VECU logged (SA 11: FF02, FF2B, FF3C, FFA1, FFBA, CCVS1, TSC1). Replay sweep of every non-FF byte of FF02/FF2B/FF3C found road speed (FF02 bytes 5-6), an FF02 byte 2 status field and FF2B byte 2 (LCD PTO/gear numbers) |
| 6. FF2B byte 2 map | In progress (`--sweep-ask`, PR #26) |
| 7. CAN3 | Not needed so far |

Still not found: odometer, gear display / RNDM box, turn signals, high beam,
battery lamp, low-DEF lamp, diff lock lamps.

## Left to try

- FF2B byte 2 values one by one for the gear display and RNDM box (PR #26).
- FF02 byte 2 status field, value by value.
- Bit-level sweeps of FF3C, FFBA and the other bytes of FF2B (the full
  sweep stepped whole bytes at 0.3 s each).
- Odometer: check whether it counts with FF02 speed running.
- Other SA 11 PGNs the real VECU did not send (it had no switches, lights or
  speed sensor input): FFxx from SA 11, value by value, for turn signals,
  high beam, diff locks.
- MID 216 PID 254 escape frames (lighting control), J1587 page-2 PIDs.

## Rules that keep sweeps clean

- Keep the engine heartbeat and the FEC0-FEFF fill running the whole time,
  and `80 2C C0`, `90 2C C0`, `E8 2C C0`, `88 31 00` on J1708
  (`telltale_step.py` does this). Otherwise the cluster sets SID 200, 201 or
  235 and the CHECK box hides real hits.
- Send nothing on CAN while A:3 is off.
- Leave FF00-FF02 from SA 00 out of CAN sweeps.
- With `--replay`, skip PGNs the heartbeat already sends
  (`--replay-skip FF02,FEF1`).
- Lamps hold their last value; sending `00` clears them, no power cycle.
  Data link faults (SID 200, 201, 235) clear with the frames above plus an
  A:3 cycle.
- Hits on the cluster's own PIDs 0x2C, 0x2F, 0x36 and 0xC3 are its fault
  counts and diagnostic replies, not controls.

## Commands

Hand test of one lamp plan:

    python telltale_step.py --plan <plan> --interface gs_usb --channel 0 --port COM11

Replay sweep of one VECU byte (button presses land in the J1708 log):

    python can_wake.py --interface gs_usb --channel 0 --replay vecu_can.csv --replay-skip FF02,FEF1 --replay-sweep FF2B:2 --sweep-values 00,20,40,60,80,A0,C0,E0
    python j1708_listen.py --port COM11 --log sweep_j1708.csv --send "90 2C C0" --send-period 0.5

Check a candidate alone:
`python j1708_listen.py --port COM11 --send "90 46 FF" --send-period 0.1`.
MIDs and PIDs are hex.

## CAN3

CAN3 goes to the radio, LECM and steering wheel module. Skip unless something
on the display needs it; then find its bitrate (250 or 500 kbit/s) and sweep
it the same way.

## Cross-checking from logs

- `la_capture.py capture` alongside, then `sweep_crosscheck.py --la <csv>`
  lists candidates that changed the cluster's own J1708 output.
- The sweep's own bus watch flags fault-report changes.
