# ATS_ETS_VolvoVNL_Cluster
Bridging physical and simulation - Connect a real 2011–2013 Volvo VNL instrument cluster and drive its gauges from American Truck Simulator or Euro Truck Simulator 2.

```
American Truck                       ESP32-S3        J1939 CAN1 250k ─► 2012 Volvo VNL
Simulator   ──────► SimHub     ────► bridge    ────► J1708/J1587 9600 ─► instrument
(telemetry)         (USB serial)                ────► analog stand-ins ─► cluster
                                                       (fuel, air)        21844839-P01
```

> **Status: bench testing (December 2026).** Both buses work in both
> directions. With a scripted engine heartbeat the tach, oil pressure,
> coolant and DEF gauges follow the bus, fuel and air follow analog inputs,
> and most telltales and LCD warnings are mapped
> ([messages.md](docs/messages.md)). The speedometer follows the VECU's
> FF02 frame, found by logging a real VECU and replaying it. Not found yet:
> odometer, gear display, turn signals, high beam, battery lamp, low-DEF
> lamp and diff lock lamps.

## The vehicle ECU

The cluster expects the truck's vehicle ECU (VECU, MID 144) on J1708. Without
it the cluster stores SID 201 (VECU lost) and the DID shows "J1587
Communication Error with Vehicle ECU" when a menu is opened. Sending J1587
PID 44 from MID 144 (`90 2C C0`) and cycling A:3 clears it. The same trick
clears SID 200 (engine, `80 2C C0`) and SID 235 (airbag, `E8 2C C0`). Road
speed comes from the VECU too: Volvo proprietary FF02 from SA 0x11, not
CCVS1. A real VECU on the bench ([vecu_bench.md](docs/vecu_bench.md)) was
logged and replayed to find it; `can_wake.py --kmh` now sends it.

## Repository layout

| Path | What it is |
|---|---|
| [`docs/plan.md`](docs/plan.md) | The four-step plan from bench to game, what is done and what the firmware must send |
| [`docs/feasibility.md`](docs/feasibility.md) | Can it be done, what it costs, phases and risks |
| [`docs/pinout.md`](docs/pinout.md) | Connector A/B/C pins confirmed so far, and what still needs a meter |
| [`docs/wiring.md`](docs/wiring.md) | Bench wiring: power and the A:3 key relay, CAN1, J1708, ESP32-S3, logic analyzer |
| [`docs/harness.md`](docs/harness.md) | Annotated photos of the harness connectors, with wire colors and codes per cavity |
| [`docs/parts.md`](docs/parts.md) | Parts list: bought, on hand, still to buy |
| [`docs/sweep_plan.md`](docs/sweep_plan.md) | How to find the cluster's messages without a real truck |
| [`docs/messages.md`](docs/messages.md) | Confirmed J1939 PGNs and J1587 PIDs per gauge and lamp, what was tried, what's left |
| [`docs/vecu_bench.md`](docs/vecu_bench.md) | The real VECU on the bench: pins, speed-sensor drive, logging and replay |
| [`docs/data_links.md`](docs/data_links.md) | Notes from Volvo bulletin 371-44: bus topology, MIDs, data link fault codes, voltages, termination |
| [`docs/stalk.md`](docs/stalk.md) | Stalk buttons, DID menus, cluster self test and fault code screens, with bench steps |
| [`docs/analog.md`](docs/analog.md) | Fuel, air and DEF gauge inputs, measured needle maps, MCP4728 drive |
| [`firmware/`](firmware/README.md) | ESP32-S3 firmware: J1708 to USB bridge and a bench button on GPIO41 (stage 1 only) |
| [`tools/`](tools/) | Bus listeners and senders, the engine heartbeat, sweeps (bus watch, button), the telltale hand test, logic analyzer capture and cross-check |

## Hardware

- Volvo VN/VNL instrument cluster, part **21844839-P01** (from a 2012 VNL,
  old-style VN generation), with a matching harness set
- ESP32-S3 dev board: built-in CAN (TWAI) for J1939 CAN1, a UART for J1708
- SN65HVD230 CAN transceiver
- XY-485 style RS-485 module (TVS protected, 4.7 kΩ bias fitted, auto
  direction) for J1708, with its 120 Ω terminator (R9, "121") removed
- CANable 2.0 (120 Ω jumper fitted) with python-can or SavvyCAN for listening and sweeping from a PC
- 8-channel logic analyzer, and a push button on GPIO41 to mark changes during sweeps
- LCUS-1 USB relay that power-cycles A:3 (the key)
- A real VECU (21720493-P02) for logging and replaying its frames
- Bench power supply, current-limited to about 1 A for the first power-up

Full list with prices in [docs/parts.md](docs/parts.md).

## Plan

The goal is every gauge and telltale the cluster supports working in game.
Details in [docs/plan.md](docs/plan.md).

1. **Bench bring-up and listen:** done.
2. **Sweep and map:** mostly done. Engine gauges, speedometer, DEF, fuel,
   air, and most telltales and LCD warnings are mapped. Left: odometer, gear
   display, turn signals, high beam, battery, low-DEF and diff lock lamps.
3. **ESP32-S3 firmware:** stage 1 (J1708 bridge and button) done; the bridge
   that drives the cluster on its own is next.
4. **Game link:** SimHub or scs-sdk bridge from ATS/ETS2 telemetry; not started.

## License

MIT, see [LICENSE](LICENSE).
