# Plan

The goal: every gauge and telltale the cluster supports works from ATS and
ETS2. Done means every item on the step 2 checklist works in game.

## 1. Bench bring-up and listen (done)

Cluster on the [bench wiring](wiring.md), logging CAN1 and J1708. Cluster is
SA 0x17 on CAN1 and MID 140 on J1708; both buses work both ways. Tools:
`can_listen.py`, `can_send.py`, `j1708_listen.py` in [tools/](../tools/).

## 2. Sweep and map every gauge and telltale (done)

Results in [messages.md](messages.md) (bus) and [analog.md](analog.md)
(wired inputs); sweep status in [sweep_plan.md](sweep_plan.md).

| Done | Left |
|---|---|
| Tach, oil pressure, coolant (engine heartbeat, SA 00) | RNDM gear box: parked, needs a real I-Shift TECU log |
| Speedometer (FF02 from SA 11, bytes 5-6) | Low-DEF lamp |
| LCD engine brake level (FF2B from SA 11, byte 2) | Odometer: confirm it counts with FF02 speed (the trip meter seems to) |
| DEF gauge (FE56 from SA 00) | |
| Turn signals, high beam, dash lighting (FF25 from SA 37, LCM) | |
| Fuel and both brake air gauges (analog, ranges measured) | |
| P, i, STOP, check engine, CHECK, ABS, trailer ABS, TCS, glow plug | |
| Airbag warning, engine brake, retarder temp, water in fuel, sump temp, REGEN, cruise "CC" | |
| Battery lamp (wired, C:7 to +12 V through 1 kΩ = off), seat belt lamp (wired, C:3) | |
| Clearing the cluster's data link faults (SID 200, 201, 235) | |
| Stalk menu buttons (4-button board, [stalk.md](stalk.md)) | |

Out of scope: diff locks and other wired telltales, hill start assist,
reverse lamps.

Tools: `test_panel.py` drives every mapped function from a browser,
`telltale_step.py` for lamp hand tests, `can_wake.py --replay-sweep` for
VECU frames, `sweep_watch.py` for range sweeps.

## 3. ESP32-S3 firmware (stage 1 done)

Stage 1 in `firmware/` is the J1708 bridge, the GPIO41 button, the GPIO7
speed-sensor output and the GPIO48 J1708 status LED. A custom ESP32-S3
driver board (CAN, J1708, DAC air and fuel drive, C:7 battery lamp
pull-up, C:3 seat belt ground, stalk passthrough) is in PR #32. Stage 2 firmware drives the
cluster on its own and takes gauge values over USB serial. It must:

- Always send the engine heartbeat from SA 00: EEC1, ET1, EFL/P1, DM1 and
  the FEC0-FEFF fill (all FF, 1 s). Without the fill the cluster sets
  SID 200 ("J1939 Communication Error") about 18 s after key-on.
- Send FF02 from SA 11 every 10 ms: `FC 81 01 FE <spd lo> <spd hi> 00 FF`,
  speed 1/256 km/h. Send FF2B from SA 11 every 50 ms:
  `C7 <engine brake> CF FF F7 DF FF FF` (byte 5 `F7` keeps the "Neutral
  Secured is not detected" message away).
- Send FF25 from SA 37 (turn signals, high beam, dash lighting) every 1 s
  and on change; idle `03 C0 FF FF FF FF CC FF`.
- Send `80 2C C0`, `90 2C C0`, `E8 2C C0` and `88 31 00` on J1708 every
  0.5 s (engine, VECU and airbag present; ABS lamp off).
- Stay silent on CAN while the cluster is off (no ACKs); start sending once
  it is heard again.
- Never send FF00-FF02 from SA 00 (reboots the cluster).
- Drive front and rear air (DAC) and fuel (DAC + sink buffer), per
  [analog.md](analog.md).

Stalk buttons need no firmware: the 4-button board is wired straight to
A:4-A:7 at +12 V ([stalk.md](stalk.md#bench-stalk-board)).

## 4. Game link (not started)

A SimHub or scs-sdk bridge maps ATS/ETS2 telemetry to each gauge and telltale.
Test against the step 2 checklist until everything supported works in game.
