# VECU bench

Goal: log what a real VECU (P/N 21720493-P02, SA 0x11 / MID 144) sends to the
cluster, then replay those frames without it. Done: road speed is FF02
bytes 5-6 (results in [messages.md](messages.md)); the VECU is no longer
needed on the bench. Pins are from the Volvo VN/VHD US07 wiring diagram
(doc 20758328), VECU = A17, sheets AE-AH. Each wire carries its printed
circuit code; match the pigtail wires by that code.

## VECU pins

| VECU pin | Wire code | Function | Bench |
|---|---|---|---|
| A:13 | F71A2 | +12 V battery (fuse F71, 10 A) | bench +12 V through a 10 A fuse |
| A:12 | X03EA28 | Ground | bench ground (same as cluster A:2) |
| A:7 | F15F1 | Key-switch feed (F15) | key +12 V, same switch as cluster A:3 |
| A:14 | F15D2 | Key-switch feed (F15) | key +12 V, same switch as cluster A:3 |
| C:4 | J1939HN1 | J1939 CAN-H | cluster A:15 (CAN1 H) |
| C:5 | J1939LN1 | J1939 CAN-L | cluster A:16 (CAN1 L) |
| C:2 | J1587HN7 | J1587 + | cluster A:17 (J1708 +) |
| C:1 | J1587LN7 | J1587 − | cluster A:18 (J1708 −) |
| B:6 | CB6A1 | Speed sensor signal | ESP32 GPIO7 through 1 kΩ (below) |
| B:20 | CB20A1 | Speed sensor − (Eaton/Meritor trucks only) | empty in Lab's pigtail |
| B:25 | CB25A1 | Speed sensor supply, ~8 V (I-Shift trucks) | leave open |
| B:15 | MB15A1 | EMS relay coil output | leave open |
| A:6 | F15E4 | Key feed for Allison/I-Shift option | leave open |

Connector C is the small middle plug (the yellow/green pairs). The CANable and
the ESP32 bridge stay on the same CAN1 and J1708 lines as now, and the CAN1
bus keeps its two 120 Ω terminations.

## Speed-sensor drive

The ESP32 bridge puts a 3.3 V, 50% square wave on GPIO7 when the PC asks
(firmware `FE 7E` command). Lab's pigtail has no wire in B:20 but has one in
B:25: on the US07 sheets, I-Shift trucks wire the output-shaft sensor (B68_B)
to B:6 + B:25 (CB6A1, CB25A1, sensor ground X03GA) instead of B:6 + B:20.

Lab's VECU (2026-12-03): B:25 is CB25A1 and reads ~8 V key-on, so it is the
sensor supply: leave it open, never ground it. B:6 idles at ~2.5 V (biased
input), below 3.3 V, so the ESP32 can drive it directly:

    GPIO7 ── 1 kΩ ── VECU B:6        (B:25 open, no capacitor)
    ESP32 GND ────── bench ground

The 0-3.3 V swing crosses the 2.5 V idle level both ways. If nothing reacts,
make GPIO7 pull B:6 low instead: 2N7002 drain to B:6, source to ground, gate
to GPIO7 through 100 Ω with 100 kΩ gate to ground.

Rough scale: ~27,000 pulses per mile (16-tooth tone wheel, 3.36 axle,
500 rev/mile tires), so ~370 Hz at 50 mph. The VECU's own pulses-per-mile
setting decides the real scale.

## Logging run

Bridge firmware from main (`.\flash_ci.ps1 -Port COM11`).
Two windows, both logging with wall-clock times so the CSVs line up:

    python can_wake.py --interface gs_usb --channel 0 --vecu none --rpm 700 --log vecu_can.csv
    python j1708_listen.py --port COM11 --log vecu_j1708.csv --vss "0,50,100,200,400,600,800,0" --vss-hold 20

`--vecu none` keeps only the engine frames (SA 00), so the real VECU is the
only one sending VECU messages. Press the GPIO41 button when the speedo moves;
the press lands in vecu_j1708.csv. Repeat with `--rpm 0` to see whether the
VECU only reports speed with the engine running.

## Results

- The VECU sends FF02 every 10 ms with road speed `00 FE` (error) and CCVS1
  with speed 0xFE00 (error). The square wave on B:6 (0-200 Hz, also through
  a key cycle), fake TECU (ETC1/ETC2 from SA 03) and fake ABS (EBC2 from
  SA 0B) changed nothing: it never reported a speed.
- Replay with the VECU unplugged (`can_wake.py --replay vecu_can.csv`) plus a
  full `--replay-sweep` of FF02/FF2B/FF3C moved the speedo at FF02 byte 6.
- Confirmed: FF02 bytes 5-6 = road speed, 1/256 km/h, low byte first
  (`FC 81 01 FE 00 50 00 FF` = 80 km/h; 80 and 160 km/h checked). FF02 alone
  from SA 11 plus J1708 `90 2C C0` is enough; `can_wake.py --kmh` sends it.
  Seat belt lamp comes on with speed (C:3 unwired).
- Also found by the sweep: FF02 byte 2 (status field, unmapped) and FF2B
  byte 2 (LCD PTO and gear numbers, being mapped).

Frame table and the full list of what was tried: [messages.md](messages.md).
Replay options: [tools README](../tools/README.md#vecu-replay).

## Left

- Minimum frame set: which other SA 11 frames (TSC1, FF2B, FF3C, FFA1,
  FFBA, AMB) the cluster needs at all (`--replay-skip`).
- FF2B byte 2 map (gear display / RNDM box), FF02 byte 2, FF3C.
