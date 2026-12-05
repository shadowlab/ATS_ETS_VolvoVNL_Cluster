# Plan

The goal: every gauge and telltale the cluster supports works from ATS and
ETS2. Done means every item on the support checklist from step 2 works in game.

## 1. Bench bring-up and listen (done)

Cluster on the [bench wiring](wiring.md), logging CAN1 and J1708. Cluster is
SA 0x17 on CAN1 and MID 140 on J1708; both buses work both ways. Tools:
`can_listen.py`, `can_send.py`, `j1708_listen.py` in [tools/](../tools/).

## 2. Sweep and map every gauge and telltale (mostly done)

Results in [messages.md](messages.md) (bus) and [analog.md](analog.md)
(wired inputs); sweep status in [sweep_plan.md](sweep_plan.md).

| Done | Left |
|---|---|
| Tach, oil pressure, coolant (engine heartbeat, SA 00) | Odometer |
| Speedometer (FF02 from SA 11, the VECU) | Gear display (RNDM) |
| DEF gauge (FE56 from SA 00) | |
| Fuel and both brake air gauges (analog, ranges measured) | Turn signals, high beam |
| P, i, STOP, check engine, CHECK, ABS, trailer ABS, TCS, glow plug | Battery lamp (always on) |
| Airbag warning, engine brake, retarder temp, water in fuel, sump temp, REGEN, cruise "CC" | Low-DEF lamp, diff lock lamps |
| Clearing the cluster's data link faults (SID 200, 201, 235) | |

Everything left has survived the J1587 and J1939 sweeps. Next: more replay
sweeps of the real VECU's frames ([vecu_bench.md](vecu_bench.md)); FF2B
byte 2 already shows PTO and gear-number messages.

Tools: `telltale_step.py` for hand tests, `sweep_watch.py` for sweeps,
`can_wake.py --replay` / `--replay-sweep` for logged modules; the bus watch
or the GPIO41 button catch changes.

## 3. ESP32-S3 firmware (stage 1 done)

Stage 1 in `firmware/` is the J1708 bridge plus the GPIO41 button. Stage 2
drives the cluster on its own and takes gauge values over USB serial. It
must:

- Always send the engine heartbeat from SA 00: EEC1, ET1, EFL/P1, DM1 and
  the FEC0-FEFF fill (all FF, 1 s). Without the fill the cluster sets
  SID 200 ("J1939 Communication Error") about 18 s after key-on.
- Send road speed as FF02 from SA 11 (bytes 5-6, 1/256 km/h, low byte
  first; 10 ms).
- Send `80 2C C0`, `90 2C C0`, `E8 2C C0` and `88 31 00` on J1708 every
  0.5 s (engine, VECU and airbag present; ABS lamp off).
- Stay silent on CAN while the cluster is off (no ACKs); start sending once
  it is heard again.
- Never send FF00-FF02 from SA 00 (reboots the cluster).
- Drive front and rear air (MCP4728) and fuel (sink buffer), per
  [analog.md](analog.md).
- Nothing for the stalk buttons: the 4-button board is wired straight to
  A:4-A:7 at +12 V ([stalk.md](stalk.md#bench-stalk-board)).

## 4. Game link (not started)

A SimHub or scs-sdk bridge maps ATS/ETS2 telemetry to each gauge and telltale.
Test against the step 2 checklist until everything supported works in game.
