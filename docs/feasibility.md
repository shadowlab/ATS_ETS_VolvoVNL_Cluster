# Feasibility

**Short answer: doable.** On the bench every needle, the turn signals, high
beam and most lamps and LCD messages work without the truck's other modules.
The standard engine gauges were easy; road speed, turn signals and high beam
are Volvo messages that took logging a real VECU and LCM.

## Status (December 2026)

| Area | Known | Still open |
|---|---|---|
| Power and ground | A:1 battery (always on), A:2 the only ground, A:3 key-switch feed; A:1 + A:3 wake it, A:3 acts as the key | — |
| J1939 CAN1 | A:15/A:16, 250 kbit/s; cluster is SA 0x17; bench needs the CANable's 120 Ω | — |
| J1708/J1587 | A:17/A:18, 9600 baud; cluster is MID 140; VECU, engine and airbag "present" via PID 44 | — |
| Gauges on the bus | Tach, oil pressure, coolant from SA 00; DEF from FE56; speedometer from VECU FF02 (SA 11) | Odometer (trip meter seems to count with speed; not confirmed) |
| Analog gauges | Fuel and both brake air gauges mapped ([analog.md](analog.md)) | Build the drive (driver board, PR #32) |
| Telltales and display | Turn signals, high beam, dash lighting (LCM FF25, SA 37), LCD engine brake level (FF2B), battery lamp (wired, C:7), most other lamps and LCD warnings ([messages.md](messages.md)) | Low-DEF lamp; RNDM gear box (parked) |
| CAN3 | Radio, LECM, steering wheel module | Not needed for gauges |

Blind sweeps found the standard lamps; logging a real module found the
rest: the VECU gave road speed and the LCD engine brake level, the LCM gave
turn signals and high beam. The RNDM gear box would need the same with a real
I-Shift TECU, which costs too much for this project. Diff locks and other
wired telltales, hill start assist and reverse lamps are out of scope.

Full pin tables: [pinout.md](pinout.md). Parts: [parts.md](parts.md).

## Which cluster

"2011–2019 VNL" spans two different trucks. Volvo replaced the VN with an
all-new VNL for the 2019 model year, with a new cluster and electrical
architecture that has almost no public documentation. This project uses the
**old-style VN cluster** (about 2011 to 2017), which keeps the A/B/C connector
layout Volvo has used since the 2004 VN.

The cluster bought for this build is **21844839-P01**, from a 2012 VNL. A
sibling part, 21844834-P01, turns up pulled from 2013 VNLs, so the 218448xx
numbers look like option variants of the same cluster. Its pinout comes from
the 2011–2013 VNL wiring diagram (bridgeplan 21849527, sheets BA and BB).

## What shapes the design

- **Three buses, one that matters most.** The cluster sits on J1939 CAN1
  (250 kbit/s), J1708/J1587 (9600 baud) and a CAN3 subnet. CAN3 only goes to
  the radio and sleeper climate module (LECM), so one CAN channel plus one
  J1708 transceiver covers the gauges.
- **The cluster wants its VECU.** Without it the cluster logs SID 201 and
  shows "J1587 Communication Error with Vehicle ECU" when a menu opens.
  `90 2C C0` (MID 144 PID 44) clears it. Road speed comes from the VECU's
  proprietary FF02, not CCVS1, so the bridge fakes the VECU (SA 0x11) too.
- **ACC input, no ignition input.** B:23 is fed from the accessory (ACC)
  rail through fuse F02, but no cluster pin connects to the ignition rail.
  A:3 is fed from F15, the battery supply to the key switch, which stays
  live with the key off. On the bench A:1 + A:3 wake it, B:23 changes
  nothing, and the needles follow the engine heartbeat with no key message.
- **Some gauges are wired straight to sensors.** Fuel level and the five air
  pressures are analog inputs on connector B, not network messages. They need
  stand-in signals: a DAC for air, a DAC plus sink buffer for fuel.
- **No existing project.** No published project drives this cluster from ATS.
  Closest relatives: [CarCluster](https://github.com/jakka351/carcluster)
  (ESP32 + CAN + SimHub), and a VW Constellation truck cluster on xsimulator
  that drives the steppers directly.
- **No real truck to capture from.** Messages are found by listening first,
  then sweeping; VECU and LCM frames by logging used modules on the bench
  and replaying them. See [sweep_plan.md](sweep_plan.md).

## Hardware

| Role | Part |
|---|---|
| Bridge | ESP32-S3: CAN1 on the built-in TWAI controller, J1708 on a UART |
| CAN1 transceiver | SN65HVD230 module |
| J1708 transceiver | XY-485 (auto direction, 4.7 kΩ bias already fitted; remove R9) |
| Sniffing | CANable 2.0 with python-can; 8-channel logic analyzer for J1708 |
| Reference | Used VECU 21720493-P02 and LCM 20976406-03, logged once; not needed to drive the cluster |
| Spare | ESP32-CAN-X2, for CAN3 or as a second sniffer |
| Analog stand-ins | DAC (3× MCP4725 on the driver board); op-amp + MOSFET sink buffer for fuel |

**Cost so far:** about $241 for the cluster and harness, plus about $60 for
the transceivers, CANable and logic analyzer, plus the used VECU and LCM
(prices not recorded). Left to pay for: the driver board and its parts
(PR #32).

## ATS side

Solved. SCS's Telemetry SDK feeds either **SimHub** (least PC-side code) or the **scs-sdk-plugin** (RenCloud fork) shared
memory, readable from Python with `truck-telemetry`. Between them they expose
RPM, speed, odometer, cruise, parking brake, fuel, AdBlue, oil pressure and
temperature, coolant, air pressure and warning, battery voltage, blinkers,
beams and backlight.

## Phases

| Phase | Goal | Difficulty | State |
|---|---|---|---|
| 1. Bench power | Cluster wakes | Easy | Done |
| 2. Listen | Log what the cluster sends on CAN1 and J1708, including requests | Easy | Done |
| 3. Standard J1939 | Tach, speedo, coolant, oil move | Moderate | Done; speedo needed Volvo FF02 |
| 4. J1587 and VECU | VECU lost fault (SID 201) cleared | Moderate to hard | Done (`90 2C C0`) |
| 5. Analog gauges | Fuel and air pressure needles | Moderate | Mapped; drive hardware to build |
| 6. Telltales and display | Blinkers, high beam, warnings, display pages | Hard | Done except the low-DEF lamp and RNDM box |
| 7. ESP32-S3 bridge | Drives the cluster on its own | Moderate | Stage 1 (J1708 bridge) done; driver board in design (PR #32) |
| 8. ATS link | SimHub feeding everything | Easy | Not started |

## Risks and fallbacks

- **The RNDM gear box stays blank** unless a real I-Shift TECU log turns up.
- **Used clusters age badly** (cracked solder joints, dead steppers). The 10
  steppers clip in and cost about $14 each.
- **The XY-485 runs a MAX485 below its rated 5 V.** Common at 9600 baud; if
  J1708 reception is flaky, swap in a 3.3 V MAX3485-class transceiver.

## Sources

- [Volvo 2013 VN wiring diagram (body builder), bridgeplan 21849527](https://www.volvotrucks.us/media/vtna/files/shared/body-builder/wiring-diagrams/april-2017-2013-obd-bridgeplan-21849527-09-1.pdf)
- [Volvo Group 37 schematic index, VN/VHD from 2003](https://class8truckparts.com/media/file/PV776-20014399.pdf)
- [Service bulletin, 2013–2015 VN: J1587 communication error](https://static.nhtsa.gov/odi/tsbs/2015/SB-10058902-3344.pdf)
- [Service bulletin, MY2018–2019: cluster MID 140 watchdog timeout](https://static.nhtsa.gov/odi/tsbs/2019/MC-10161913-9999.pdf)
- [SCS Telemetry SDK](https://modding.scssoft.com/wiki/Documentation/Engine/SDK/Telemetry), [scs-sdk-plugin](https://github.com/Spedcord/scs-sdk-plugin), [truck-telemetry](https://pypi.org/project/truck-telemetry)
- [TruckersReport: VNL cluster has 10 clip-in steppers](https://www.thetruckersreport.com/truckingindustryforum/goto/post?id=5813032)
