# Driver board (framework)

The final host for the cluster: ESP32-S3-WROOM-1, CAN1, J1708 and the
analog gauge drivers, with pluggable terminal blocks for the harness wires
and one USB-C port to the PC. Not a debug board. This is the block plan and
net list, **not a schematic**. Part numbers are placeholders until each
block is approved.

Status: **Decided** = Lab's call. **Proposed** = waiting for Lab's OK.

## Block diagram

```mermaid
flowchart LR
  USB["USB-C<br/>(native USB: data + flashing + 5 V)"] --> LDO["3.3 V LDO"]
  USB --> DAC
  LDO --> MCU
  MCU["ESP32-S3-WROOM-1"] -- "TWAI + Rs" --> CANX["P3 CAN xcvr<br/>+120 Ω jumper"]
  MCU -- "UART1 (TX = DE)" --> J17["P4 J1708 xcvr<br/>bias, filter, TVS"]
  MCU -- "I2C (shifted)" --> DAC["MCP4728 @ 5 V"]
  DAC -- "A, B" --> AIR["Air outputs<br/>1 kΩ series"]
  DAC -- "C" --> FUEL["Fuel sink<br/>MCP6002 + 2N7002"]
  KS["Key sense<br/>(A:3 line)"] --> MCU
  MCU --> LED["RGB status LED"]
  CANX --> JA["J1 Cluster A"]
  J17 --> JA
  KS --- JA
  AIR --> JB["J2 Cluster B / C"]
  FUEL --> JB
```

Cluster power (A:1 battery, A:3 key, B:23 ACC) stays on Lab's own supply
and key switch, off the board. The board only shares ground (A:2) and
senses the key line.

## Rules the hardware has to allow

From the bench ([plan.md](plan.md#3-esp32-s3-firmware-stage-1-done),
[messages.md](messages.md), [analog.md](analog.md)):

- CAN1 and J1708 both needed. Engine heartbeat runs at all times while
  the cluster is on.
- CAN silent (no ACKs) while the cluster is off: firmware reads the key
  sense line and holds the CAN transceiver in standby.
- Cluster has its own termination on CAN1 (reads ~68 Ω) but the far end
  still needs 120 Ω: on-board 120 Ω, fitted by default.
- J1708: no 120 Ω, bias resistors only, driver active only for the
  dominant level.
- Air: voltage on the signal pin, 0.938 V = 0 psi, 4.889 V = 180 psi,
  so the DAC needs a 5 V reference. Unwired air inputs read 0 psi: LCD
  "Low System Air Pressure", STOP lamp and buzzer. Supply pins B:20/B:21
  stay open.
- Fuel: B:3 is pulled up (~212 Ω to 4.55 V) and needs ~20 mA sunk; DAC
  alone can't. Fast fill needs a key cycle (Lab's key switch).
- A:2 is the cluster's only ground; B:1/A:12 is sensor ground.
- No hardware for LCM (FF25), VECU (FF02, `90 2C C0`), airbag
  (`E8 2C C0`), ABS (`88 31 00`), DEF (FE56): all bus messages.

## Blocks

| Block | Status | What | Notes |
|---|---|---|---|
| MCU | Decided | ESP32-S3-WROOM-1 (N8 or N16R2; any R8 = octal PSRAM, GPIO35-37 unusable). BOOT and RESET buttons | Buttons only for recovery if a bad image stops USB |
| USB | Decided | One USB-C on native USB (GPIO19/20): PC link and firmware updates. ESD array, 5.1 kΩ CC pull-downs, no USB-UART chip | Flashing over USB Serial/JTAG, as now |
| Analog | Decided | MCP4728 at VDD 5 V (VREF = VDD), BSS138 I2C shifter, LDAC to GPIO | [analog.md](analog.md#drive-hardware) |
| Air out | Decided | DAC A → 1 kΩ → B:13 front air, DAC B → 1 kΩ → B:14 rear air | Drives the two air needles from the game |
| Fuel out | Decided | MCP6002 at 5 V, B:3 on +in, DAC C on −in, drives 2N7002 gate; drain B:3, source B:1 | Polarity per PR #16. DAC D spare |
| Terminals | Decided | 3.81 mm pluggable, right-angle PCB headers + plugs | Labels = cluster pin numbers |
| Seat belt | Decided | C:3 tied to ground (belt latched), always | Lamp off at any speed; GND position on J2 |
| Status LED | Decided | WS2812 on GPIO48 | Bus status, as in current firmware |
| P2 Power | Proposed | Board runs from USB 5 V only: 3.3 V LDO (≥600 mA) for the ESP32, 5 V straight to DAC and op-amp. No 12 V input, no buck | Under ~300 mA total; the fuel sink current comes from the cluster, not the board |
| P3 CAN | Proposed | SN65HVD230 (3.3 V), Rs pin on a GPIO, 120 Ω + jumper, CAN TVS | Rs high = standby: hardware "CAN quiet" |
| P4 J1708 | Proposed | 3.3 V RS-485 xcvr (THVD1450 / MAX3485 class), DI = GND, RE = GND, DE = UART TX inverted; 4.7 kΩ bias A up / B down; SAE J1708 RC filter; SM712 TVS | Replaces the CD4069 auto-direction chip. Pull-down on DE keeps the bus free at boot |
| P5 Key sense | Proposed | Terminal from the A:3 key line, divider + clamp into an ADC pin | Firmware knows key on/off without a relay |
| P10 Stalk | Proposed | 5-pin header for the 4-button board, 1 kΩ per line to A:4-A:7 | Passive. Could also stay off-board as now |

Dropped: 12 V input protection and buck (with P2), key/ACC switches (Lab
has a key switch), third air output on B:2, seat belt FET, debug headers
and test points.

## Terminal blocks (3.81 mm)

| Block | Pos | Net | Cluster pin | Source on board |
|---|---|---|---|---|
| J1 Cluster A (6) | 1 | GND | A:2 | Board ground (also the bench PSU −) |
| | 2 | KEY_SENSE | A:3 line | P5 divider |
| | 3 | CAN1_H | A:15 | P3 |
| | 4 | CAN1_L | A:16 | P3 |
| | 5 | J1708_A | A:17 | P4 |
| | 6 | J1708_B | A:18 | P4 |
| J2 Cluster B / C (5) | 1 | SGND | B:1 (or A:12) | Analog ground, star to GND |
| | 2 | FUEL | B:3 | Fuel sink |
| | 3 | AIR_FRONT | B:13 | DAC A |
| | 4 | AIR_REAR | B:14 | DAC B |
| | 5 | GND | C:3 seat belt | Board ground |
| J3 Stalk out (P10, 4) | 1-4 | STALK_ENTER/ESC/UP/DOWN | A:4 / A:5 / A:6 / A:7 | 1 kΩ from stalk header |

## GPIO plan

Avoids strapping pins (0, 3, 45, 46), USB (19, 20), flash/PSRAM (26-37).
CAN and J1708 RX keep the current firmware pins.

| GPIO | Net | Block |
|---|---|---|
| 0 | BOOT button | MCU |
| 1 | KEY_SENSE (ADC1) | P5 |
| 4 | CAN_TX | P3 |
| 5 | CAN_RX | P3 |
| 8 | I2C_SDA (3.3 V side) | Analog |
| 9 | I2C_SCL (3.3 V side) | Analog |
| 10 | DAC_LDAC | Analog |
| 15 | CAN_RS (high = standby) | P3 |
| 17 | J1708_DE (UART1 TX, inverted) | P4 |
| 18 | J1708_RX (UART1 RX) | P4 |
| 19 / 20 | USB D− / D+ | USB |
| 48 | RGB LED | Status |

J1708 DE: the transceiver's DI is tied low, so it drives the bus only while
DE is high. UART1 TX is inverted in the UART (`uart_set_line_inverse`), so
GPIO17 is high exactly for the 0 (dominant) bits. RE is tied low, so the
firmware hears its own frames for collision checks.

## Not included

- CAN3 (A:10/A:22): radio bus, nothing on it for gauges.
- Other wired sensors (temps on B:9-B:15, suspension air B:6/B:7, brake
  application air B:2): no gauge on this cluster needs them.
- Steering wheel buttons (C:22/C:25/C:30): PWM, not mapped.

## Next

1. Lab approves or drops P2-P5 and P10.
2. Pick parts per block, then schematic (KiCad).
3. Firmware stage 2 on this pinout.
