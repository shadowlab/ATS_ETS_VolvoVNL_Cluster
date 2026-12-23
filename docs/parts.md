# Parts

## Bought

| Part | Cost (USD) | Notes |
|---|---|---|
| Volvo VNL cluster 21844839-P01 (2012) | 144 | Arrived 2026-10-29 |
| Used VECU 21720493-P02 with harness pigtails | | Arrived 2026-12-03. Logged and replayed to find road speed (FF02); not needed to drive the cluster ([vecu_bench.md](vecu_bench.md)) |
| Used LCM 20976406-03 with harness pigtails | | Logged to find turn signals and high beam (FF25); not needed to drive the cluster ([lcm_bench.md](lcm_bench.md)) |
| Matching harness set | ~97 | Separate source |
| SN65HVD230 CAN transceiver module | ~5 | The S3 has a CAN controller but no transceiver |
| XY-485 RS-485 module (TVS, 3–30 V, auto direction) | ~8 | J1708. Remove R9 ("121", 120 Ω). Bias R1/R2 ("472", 4.7 kΩ) are already right for J1708 |
| CANable 2.0 | ~35 | candleLight firmware, WinUSB. Its 120 Ω jumper must be fitted. Used with python-can |
| 8-channel logic analyzer | ~12 | Lonely Binary, sigrok. Captures J1708 and the sweep marker |

## On hand

| Part | Use |
|---|---|
| ESP32-S3 dev board | Bridge: CAN1 on the built-in TWAI controller, J1708 on a UART |
| Autosport Labs ESP32-CAN-X2 | Spare; two CAN channels if CAN3 ever matters, or as a GVRET sniffer |
| Bench power supply | Cluster and board power |
| 120 Ω resistors | CAN1 termination (see [pinout](pinout.md#termination)) |
| Resistance decade box | Find the range each analog gauge wants |
| Inline fuses | Fused 12 V to the cluster |
| Push button on GPIO41 | Marks a lamp or needle change during sweeps and hand tests |
| 4-button board (KEY1-KEY4 + common) + 4x 1 kΩ axial | Stalk/menu buttons, common pin at +12 V, 1 kΩ inline per KEY ([stalk.md](stalk.md#bench-stalk-board)) |
| LCUS-1 USB relay (CH340) | Key cycles on A:3 from scripts (`relay_latch_test.py`) ([wiring.md](wiring.md#power)) |

## Still to buy

The driver board and its parts (3× MCP4725 DAC for air and fuel, MCP6002 +
2N7002 fuel sink buffer, transceivers, connectors): parts list in PR #32.

## Notes on the J1708 transceiver

J1708 is RS-485-style but not plain RS-485: no 120 Ω terminator, bias
resistors hold the idle state, and a sender drives only the active level.
The XY-485's CD4069UB auto-direction inverter does exactly that from TX at 9600
baud. Its transceiver is a 5 V MAX485 (rated 4.75–5.25 V) running from 3.3 V
on the bench (pin 8 measured 3.294 V). Receive and send both work at 9600
baud. Swapping A and B makes every frame bad.
