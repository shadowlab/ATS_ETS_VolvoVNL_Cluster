# ATS_ETS_VolvoVNL_Cluster
Bridging physical and simulation - Connect a real 2011–2013 Volvo VNL instrument cluster and drive its gauges from American Truck Simulator or Euro Truck Simulator 2.

```
American Truck                       ESP32-S3        J1939 CAN1 250k ─► 2012 Volvo VNL
Simulator   ──────► SimHub     ────► bridge    ────► J1708/J1587 9600 ─► instrument
(telemetry)         (USB serial)                ────► analog stand-ins ─► cluster
                                                       (fuel, air)        21844839-P01
```

> **Status: mapping done, driver board next (December 2026).** With a
> scripted engine, VECU and LCM (`tools/can_wake.py`, `tools/test_panel.py`)
> the tach, speedometer, oil pressure, coolant and DEF gauges, turn signals,
> high beam, the LCD engine brake level and most telltales and LCD
> warnings follow the bus; fuel and air follow analog inputs; the battery lamp
> is a wired input ([messages.md](docs/messages.md)). Not found: RNDM gear box
> (parked; needs a real I-Shift TECU log), low-DEF lamp. Odometer should
> count with speed (the trip meter seems to). Out of scope: diff
> locks and other wired telltales, hill start assist, reverse lamps.

## The vehicle ECU

The cluster expects the truck's vehicle ECU (VECU, SA 0x11 / MID 144).
Without it the cluster stores SID 201 (VECU lost) and the DID shows "J1587
Communication Error with Vehicle ECU" when a menu is opened. J1587 PID 44
from MID 144 (`90 2C C0`) plus an A:3 cycle clears it; `80 2C C0` (engine,
SID 200) and `E8 2C C0` (airbag, SID 235) do the same.

Road speed comes from the VECU's proprietary frame FF02 (ID `0CFF0211`),
bytes 5-6, 1/256 km/h, low byte first. FF02 alone (10 ms) plus `90 2C C0`
drives the speedometer; `can_wake.py --kmh` sends it. A real VECU
(21720493-P02) on the bench sends `00 FE` (error) there, so its frames were
logged and replayed to find this ([vecu_bench.md](docs/vecu_bench.md)).

## Repository layout

| Path | What it is |
|---|---|
| [`docs/plan.md`](docs/plan.md) | The four-step plan from bench to game, what is done and what the firmware must send |
| [`docs/feasibility.md`](docs/feasibility.md) | Can it be done, what it costs, phases and risks |
| [`docs/pinout.md`](docs/pinout.md) | Connector A/B/C pins confirmed so far, and what still needs a meter |
| [`docs/wiring.md`](docs/wiring.md) | Bench wiring: power and the A:3 key relay, CAN1, J1708, ESP32-S3, logic analyzer, VECU, stalk board |
| [`docs/harness.md`](docs/harness.md) | Annotated photos of the harness connectors, with wire colors and codes per cavity |
| [`docs/parts.md`](docs/parts.md) | Parts list: bought, on hand, still to buy |
| [`docs/sweep_plan.md`](docs/sweep_plan.md) | How messages are found without a real truck, sweep status, what is left |
| [`docs/messages.md`](docs/messages.md) | Confirmed J1939 PGNs and J1587 PIDs per gauge and lamp, what was tried, what's left |
| [`docs/data_links.md`](docs/data_links.md) | Notes from Volvo bulletins 371-44 and 431-03: bus topology, MIDs, signal sources per ECU, data link fault codes, voltages, termination |
| [`docs/lcm_bench.md`](docs/lcm_bench.md) | Real light control module on the bench: pins, how turn signals and high beam were found |
| [`docs/stalk.md`](docs/stalk.md) | Stalk buttons and the 4-button bench board, DID menus, cluster self test and fault code screens |
| [`docs/analog.md`](docs/analog.md) | Fuel, air and DEF gauge inputs, measured needle maps, MCP4728 drive |
| [`docs/board.md`](docs/board.md) | Driver board plan: block diagram, terminal blocks, GPIO plan, proposed circuits |
| [`docs/vecu_bench.md`](docs/vecu_bench.md) | Real VECU on the bench: pins, logging, replay, how road speed was found |
| [`firmware/`](firmware/README.md) | ESP32-S3 firmware (stage 1): J1708 to USB bridge, GPIO41 button, GPIO7 speed-sensor output, GPIO48 J1708 status LED |
| [`tools/`](tools/) | Bus listeners and senders, the engine/VECU heartbeat with replay and replay sweeps, sweeps (bus watch, button), the telltale hand test, the browser test panel, logic analyzer capture and cross-check |

## Hardware

- Volvo VN/VNL instrument cluster, part **21844839-P01** (from a 2012 VNL,
  old-style VN generation), with a matching harness set
- ESP32-S3 dev board: built-in CAN (TWAI) for J1939 CAN1, a UART for J1708
- SN65HVD230 CAN transceiver
- XY-485 style RS-485 module (TVS protected, 4.7 kΩ bias fitted, auto
  direction) for J1708, with its 120 Ω terminator (R9, "121") removed
- CANable 2.0 (120 Ω jumper fitted) with python-can or SavvyCAN for listening and sweeping from a PC
- 8-channel logic analyzer, and a push button on GPIO41 to mark changes during sweeps and hand tests
- LCUS-1 USB relay on A:3 (the key), for scripted key cycles
- 4-button board on the stalk inputs A:4-A:7 (menu buttons)
- Used VECU 21720493-P02 and LCM 20976406-03 with pigtails (logged once to find road speed and turn signals; not needed to drive the cluster)
- Bench power supply, current-limited to about 1 A for the first power-up

Full list with prices in [docs/parts.md](docs/parts.md).

## Plan

The goal is every gauge and telltale the cluster supports working in game.
Details in [docs/plan.md](docs/plan.md).

1. **Bench bring-up and listen:** done.
2. **Sweep and map:** done. Engine gauges, speedometer, DEF, fuel, air,
   turn signals, high beam, LCD engine brake level, battery lamp and
   most telltales and LCD warnings are mapped. RNDM box parked, low-DEF lamp
   not found.
3. **ESP32-S3 firmware and driver board:** stage 1 (J1708 bridge, button,
   VSS output, status LED) done. A custom ESP32-S3 driver board is in design
   (PR #32); stage 2 firmware, which drives the cluster on its own, follows.
4. **Game link:** SimHub or scs-sdk bridge from ATS/ETS2 telemetry; not started.

## License

MIT, see [LICENSE](LICENSE).
