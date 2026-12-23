# Bench wiring for sweeps

How the cluster, the CANable 2.0, the ESP32-S3 with its SN65HVD230, the
XY-485 and the logic analyzer connect on the bench. Cluster pins come from
[pinout.md](pinout.md) and [harness.md](harness.md); ring out every harness
wire with a meter before the first power-up.

The bench is wired in two stages. Power, J1708 and the common ground stay
the same in both; what changes is who drives CAN1.

| Stage | Plan step | CAN1 | J1708 |
|---|---|---|---|
| 1, sweep | 1–2, listen, sweep and map | The CANable sends and logs from the PC; the SN65HVD230 stays off the bus | XY-485 through the ESP32-S3, running a USB-serial passthrough |
| 2, firmware | 3–4, bridge firmware and game link | The ESP32-S3's native TWAI controller through the SN65HVD230; the CANable only listens | XY-485 on the ESP32-S3 UART, driven by the firmware |

CAN is a shared bus, so in stage 2 the CANable can stay on the same H/L pair
as a monitor and show exactly what the firmware sends.

### Stage 1: sweep

![Stage 1 wiring: sweep](images/wiring_sweep.svg)

### Stage 2: firmware

![Stage 2 wiring: firmware](images/wiring_firmware.svg)

## Power

| From | Through | To | Notes |
|---|---|---|---|
| PSU + | F1 2 A, switch S1 BATT | A:1 battery +12 V | |
| PSU + | F2 1 A, switch S2 KEY or the USB relay | A:3 F15 key-switch +12 V | The bench key; see below |
| PSU + | F3 1 A, switch S3 ACC | B:23 ACC +12 V | Its own switch, so key off and key at ACC can be simulated |
| PSU + (after F2, with KEY) | 1 kΩ | C:7 | Optional: battery lamp off |
| PSU − | | A:2 ground | The cluster's only ground |

A:1 stays live; only A:3 is switched. For scripted key cycles an LCUS-1 USB
relay (CH340, 9600 baud) takes S2's place: NC contact between PSU +12 V and
the A:3 fuse, so the relay idle means key on. `relay_latch_test.py` drives
it (on `A0 01 01 A2`, off `A0 01 00 A1`).

Bench supply at 12–13.5 V with the current limit around 1 A. The fuse
values are a starting guess sized above what the cluster should draw; the
current limit is the real protection. Power-up order is A:2, A:1, A:3, then
B:23 ([pinout.md](pinout.md#first-power-up)).

## CAN1 (J1939, 250 kbit/s)

| Cluster | CANable 2.0 (both stages) | SN65HVD230 (stage 2 only) |
|---|---|---|
| A:15 CAN H (yellow) | H | CANH |
| A:16 CAN L (green) | L | CANL |
| | GND to common ground | GND to ESP32 GND |

Use twisted pair. In stage 2, keep the CANable's stub short and put the
SN65HVD230 at the far end of the bus from the cluster.

**Termination:** a CAN bus wants exactly two 120 Ω resistors, one at each
end. First measure A:15 to A:16 on the cluster alone, power off:

- About 120 Ω: the cluster terminates its own end.
- About 60–70 Ω: not a plain 120 Ω terminator. Lab's cluster reads about
  68 Ω, and the CANable's 120 Ω jumper still has to be fitted for traffic
  to work. Don't skip it because of this reading.
- Open: add a loose 120 Ω across A:15/A:16 at the cluster.

The other end depends on the stage:

- **Stage 1:** the CANable is the far end. Fit its 120 Ω jumper.
- **Stage 2:** the SN65HVD230 is the far end. Most of these boards carry
  their own 120 Ω (often marked R2, "121"), so keep it and remove
  the CANable's jumper.

With everything wired and the power off, CAN H to CAN L should read about
60 Ω, or somewhat less if the cluster's own reading is low as above. About
40 Ω with a cluster that reads 120 Ω alone means three terminators: pull the
CANable's jumper.

## J1708 / J1587 (9600 baud)

| Cluster | XY-485 |
|---|---|
| A:17 J1708 A (+) | A |
| A:18 J1708 B (−) | B |

Twisted pair, **no** terminator: remove R9 (120 Ω, "121") from the XY-485
and keep the 4.7 kΩ bias resistors R1/R2 ([parts.md](parts.md#notes-on-the-j1708-transceiver)).

## ESP32-S3

| ESP32-S3 | To | Signal |
|---|---|---|
| 3V3 | SN65HVD230 3V3 | 3.3 V supply |
| GND | SN65HVD230 GND, common ground | |
| GPIO4 | SN65HVD230 CTX | TWAI TX |
| GPIO5 | SN65HVD230 CRX | TWAI RX |
| 3V3 | XY-485 VCC | 3.3 V supply |
| GPIO17 | XY-485 TXD | UART1 TX |
| GPIO18 | XY-485 RXD | UART1 RX |
| GND | XY-485 GND, common ground | |
| GPIO6 | logic analyzer CH4 only | Marker: high while the bridge sends a J1708 frame |
| GPIO7 | VECU speed-sensor input (VECU bench only) | VSS square wave, see [vecu_bench.md](vecu_bench.md) |
| GPIO48 | onboard RGB LED (no wiring) | J1708 status: red none, yellow partial, green cluster + VECU |
| GPIO41 | push button to GND | "I saw a change" button; internal pull-up, reported to the PC (and clip analyzer CH5 here to see presses on the capture) |

In stage 1 only the XY-485 rows (3V3, GPIO17, GPIO18, GND) are wired; the
SN65HVD230 rows are stage 2.

Everything on the ESP32 side is 3.3 V logic. The SN65HVD230 runs from 3.3 V.
The XY-485 accepts 3–30 V on VCC through an onboard regulator, and its
MAX485 and CD4069UB auto-direction inverter run from that regulated rail.
The MAX485's RXD swings to its own supply, so feeding VCC from the ESP32's
3V3 pin keeps RXD at or below 3.3 V whatever regulator the board carries.
The MAX485 then runs at about 3.1 V, below its 4.75–5.25 V rating, which is
usually fine at 9600 baud. Never put 5 V on an ESP32-S3 GPIO.

Why not the 5V pin: on many ESP32-S3 boards it isn't connected to USB, so it
only works as a power input (Lab's reads about 1.3 V with USB plugged in).
Some boards join it with an IN-OUT solder bridge. If J1708 reception is
flaky, feeding VCC with 5 V gives the MAX485 a full 3.3 V from the module's
regulator; that was measured on Lab's board (pin 8 at 3.29 V from 5 V in), so
TXD/RXD stay at 3.3 V that way too.

The pins are a suggestion: the TWAI controller and UART1 can use almost any
GPIO. These avoid the strapping pins (0, 3, 45, 46), native USB (19, 20) and
the flash and PSRAM pins (26–37). The firmware in step 3 will use the same
pins.

Notes:

- Board labels for TXD and RXD on these RS-485 modules aren't consistent. If
  no bytes arrive, swap GPIO17 and GPIO18.
- Until firmware sets up the TWAI controller, GPIO4 floats and the
  transceiver could hold the bus dominant. That's why the SN65HVD230 stays
  off the bus in stage 1. If it has to stay wired, pull CTX up to 3.3 V
  with 10 kΩ.
- In stage 1, J1708 reaches the PC through the ESP32 running the bridge
  firmware ([firmware/](../firmware/README.md)). A 3.3 V USB-serial adapter
  can take the ESP32's place on the XY-485 (VCC, TXD, RXD, GND) for
  `j1708_listen.py` instead.

## Stalk buttons (4-button board)

| From | Through | To |
|---|---|---|
| PSU + (after F2, so off with KEY) | | Board common pin (silkscreened GND) |
| KEY1 | 1 kΩ | A:6 Up |
| KEY2 | 1 kΩ | A:7 Down |
| KEY3 | 1 kΩ | A:5 Esc |
| KEY4 | 1 kΩ | A:4 Enter |

The common pin is +12 V; the stalk inputs are active-high. Not connected to
the ESP32-S3. Details: [stalk.md](stalk.md#bench-stalk-board).

## Logic analyzer (8 channels)

| Channel | Probe | What you see |
|---|---|---|
| CH0 | GPIO4 / CTX (stage 2) | CAN frames the ESP32 sends |
| CH1 | GPIO5 / CRX (stage 2) | Everything on CAN1, including the cluster |
| CH2 | GPIO17 / XY-485 TXD | J1708 bytes the ESP32 sends |
| CH3 | GPIO18 / XY-485 RXD | J1708 bytes on the bus |
| CH4 | GPIO6 | High while the bridge sends a J1708 frame, to line captures up with candidates |
| CH5–7 | spare | |
| GND | common ground | |

The analyzer's CHn silkscreen is sigrok's Dn, as PulseView and
`tools/la_capture.py` name them. Setup
and a self-test that needs only the ESP32 are in the
[tools README](../tools/README.md#logic-analyzer-lonely-binary-8-channel).

Probe the 3.3 V logic side only, never the 12 V lines, CAN H/L or J1708 A/B.
In PulseView, decode CH1 as CAN at 250 kbit/s and CH3 as UART at 9600 8N1.
In stage 1 there is no logic-level CAN signal to probe, so CAN traffic is
watched through the CANable instead.

## Common ground

PSU −, cluster A:2, the CANable, the SN65HVD230 (stage 2), the XY-485, the ESP32-S3 and
the analyzer all share one ground. Wire each board's GND to the bench ground
rather than relying on the USB cables. Keep the bench supply's output
floating (− not strapped to earth) so the PC's USB ground and the supply
don't fight.

## VECU (logging only)

A real VECU (21720493-P02, SA 0x11 / MID 144) goes on the same power,
CAN1 and J1708 lines as the cluster, to log what it sends. Only needed for
logging: the cluster runs without it once its frames are replayed. Pins from
the Volvo VN/VHD US07 wiring diagram (doc 20758328, VECU = A17, sheets
AE-AH); match each pigtail wire by its printed code
(annotated photos: [A](images/harness/vecu_A.jpg), [B](images/harness/vecu_B.jpg), [C](images/harness/vecu_C.jpg)). Logging and replay steps:
[vecu_bench.md](vecu_bench.md).

![VECU bench wiring](images/wiring_vecu.svg)

| VECU pin | Wire code | Function | To |
|---|---|---|---|
| A:13 | F71A2 | Battery +12 V (F71, 10 A) | PSU + through a 10 A fuse, always on like cluster A:1 |
| A:12 | X03EA28 | Ground | Common ground (cluster A:2) |
| A:7, A:14 | F15F1, F15D2 | Key-switch feed (F15) | Same switch or relay output as cluster A:3 |
| C:4 / C:5 | J1939HN1 / J1939LN1 | CAN1 H / L | Cluster A:15 / A:16 |
| C:2 / C:1 | J1587HN7 / J1587LN7 | J1708 + / − | Cluster A:17 / A:18 |
| B:6 | CB6A1 | Speed sensor signal (idles ~2.5 V) | ESP32 GPIO7 through 1 kΩ |
| B:25 | CB25A1 | Speed sensor supply, ~8 V key-on (I-Shift wiring) | **Leave open, never ground** |
| B:20 | CB20A1 | Speed sensor − (Eaton/Meritor wiring) | Empty in this pigtail |
| B:15, A:6 | MB15A1, F15E4 | EMS relay coil out, I-Shift/Allison key feed | Leave open |

Connector C is the small 5-cavity plug (C:3 empty; yellow/green CAN pair).
The VECU is a stub on CAN1, so the termination stays as above (two 120 Ω,
~60 Ω total). The CANable and the ESP32 bridge stay on the bus as monitors.

Speed input: a 3.3 V 50% square wave from GPIO7 (bridge firmware `FE 7E`
command) crosses B:6's 2.5 V idle level. At 0-200 Hz no VECU frame changed
([messages.md](messages.md)); the speedo was found by replaying the log
instead.

## LCM bench

Real light control module next to the cluster, for the turn signal and high beam messages: [lcm_bench.md](lcm_bench.md).

![LCM bench wiring](images/wiring_lcm.svg)
