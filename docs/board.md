# Driver board (framework)

One board that replaces the bench rig: ESP32-S3-WROOM-1, CAN1, J1708,
the analog gauge drivers and cluster power, with terminal blocks for the
harness wires. This is the block plan and net list, **not a schematic**.
Part numbers are placeholders until each block is approved.

Status of each block: **Core** = asked for by Lab. **Proposed** = waiting
for Lab's OK (list at the end).

## Block diagram

```mermaid
flowchart LR
  PIN["J1 12 V in"] --> PROT["P1 Input protection<br/>fuse, reverse, TVS"]
  PROT --> BUCK["P2 Buck 12→5 V"]
  USB["P8 USB-C<br/>(native USB)"] --> OR["5 V OR"]
  BUCK --> OR --> LDO["3.3 V LDO"]
  OR --> DAC
  LDO --> MCU

  PROT --> FA1["F A:1 battery"]
  PROT --> SWK["P5 High-side switch<br/>A:3 KEY"]
  PROT --> SWA["P5 High-side switch<br/>B:23 ACC"]

  MCU["ESP32-S3-WROOM-1"] -- "TWAI + Rs" --> CANX["P3 CAN xcvr<br/>+120 Ω jumper"]
  MCU -- "UART1 + DE" --> J17["P4 J1708 xcvr<br/>bias, filter, TVS"]
  MCU -- "I2C (shifted)" --> DAC["MCP4728 @ 5 V"]
  DAC -- "A, B" --> AIR["Air outputs<br/>1 kΩ series"]
  DAC -- "C" --> FUEL["Fuel sink<br/>MCP6002 + 2N7002"]
  DAC -- "D" --> AIR3["P6 3rd air output<br/>(B:2)"]
  MCU --> SWK
  MCU --> SWA
  MCU --> SB["P7 Seat belt<br/>low-side (C:3)"]
  KEYIN["P5 Key switch in"] --> MCU
  SENSE["P5 Vin / A:3 sense"] --> MCU
  MCU --> LED["P9 RGB LED,<br/>button, test points"]

  CANX --> JA["J2 Cluster A"]
  J17 --> JA
  FA1 --> JA
  SWK --> JA
  SWA --> JB["J3 Cluster B"]
  AIR --> JB
  FUEL --> JB
  AIR3 --> JB
  SB --> JC["J5 C:3"]
  STALK["P10 Stalk passthrough<br/>4× 1 kΩ"] --> JA
```

## Rules the hardware has to allow

From the bench ([plan.md](plan.md#3-esp32-s3-firmware-stage-1-done),
[messages.md](messages.md), [analog.md](analog.md)):

- CAN1 and J1708 both needed. Engine heartbeat runs at all times while
  the cluster is on.
- CAN silent (no ACKs) while the cluster is off. The board knows "off" from
  the A:3 switch it drives, and can hold the transceiver in standby.
- Cluster has its own termination on CAN1 (reads ~68 Ω) but the far end
  still needs 120 Ω: on-board 120 Ω, fitted by default.
- J1708: no 120 Ω, bias resistors only, driver active only for the
  dominant level.
- Air: voltage on the signal pin, 0.938 V = 0 psi, 4.889 V = 180 psi.
  DAC needs a 5 V reference. Supply pins B:20/B:21 stay open.
- Fuel: B:3 is pulled up (~212 Ω to 4.55 V) and needs ~20 mA sunk; DAC
  alone can't. Fast fill needs an A:3 key cycle.
- A:2 is the cluster's only ground; B:1/A:12 is sensor ground.
- No hardware needed for LCM (FF25), VECU (FF02, `90 2C C0`), airbag
  (`E8 2C C0`), ABS (`88 31 00`), DEF (FE56): all bus messages.

## Blocks

| Block | Status | What | Notes |
|---|---|---|---|
| MCU | Core | ESP32-S3-WROOM-1 (N8 or N16R2; any R8 = octal PSRAM, so GPIO35-37 unusable) | BOOT (GPIO0) and EN buttons |
| Analog | Core | MCP4728 at VDD 5 V (VREF = VDD), 2× BSS138 I2C shifter, LDAC to GPIO | Same as [analog.md](analog.md#drive-hardware) |
| Air out | Core | DAC A → 1 kΩ → B:13, DAC B → 1 kΩ → B:14 | |
| Fuel out | Core | MCP6002 at 5 V, B:3 on +in, DAC C on −in, drives 2N7002 gate; drain B:3, source B:1 | Polarity per PR #16 |
| Terminals | Core | Pluggable 5.08 mm blocks, grouped per cluster connector (below) | Labels = cluster pin numbers |
| P1 Input | Proposed | Blade or SMD fuse, P-FET reverse protection, TVS (SMBJ24A-class) | |
| P2 Power | Proposed | Buck 12 → 5 V ≥1 A, 3.3 V LDO ≥800 mA, USB 5 V diode-ORed in | Board flashes and talks over USB with no 12 V |
| P3 CAN | Proposed | SN65HVD230 (3.3 V), Rs pin on a GPIO, 120 Ω + jumper, CAN TVS | Rs high = standby (receive only): hardware "CAN quiet" |
| P4 J1708 | Proposed | 3.3 V RS-485 xcvr (THVD1450 / MAX3485 class), DI = GND, DE = inverted UART TX, RE = GND; 4.7 kΩ bias A up / B down; SAE J1708 RC filter; SM712 TVS | Inverting TX in the UART replaces the CD4069 auto-direction chip. DE pull-down so the bus is free at boot |
| P5 Key | Proposed | High-side switches for A:3 (KEY) and B:23 (ACC), default off; key switch input terminal; dividers sensing Vin and A:3 | Firmware owns key cycles (fuel fast fill, game ignition), and knows when to stay quiet on CAN. Replaces the LCUS-1 relay |
| P6 3rd air | Proposed | DAC D → 1 kΩ → B:2 (brake application air) | Uses the spare channel; unmapped gauge, harmless if unused |
| P7 Seat belt | Proposed | 2N7002 low-side on C:3 | Belt lamp from game state instead of always on with motion |
| P8 USB | Proposed | USB-C to GPIO19/20, ESD array, 5.1 kΩ CC pull-downs | Native USB only, no UART bridge chip |
| P9 Status/debug | Proposed | WS2812 on GPIO48, button header GPIO41, VSS header GPIO7, logic analyzer header, UART0 header, test points on 12 V/5 V/3.3 V/CAN/J1708/DAC outs | Same pins as current firmware |
| P10 Stalk | Proposed | 5-pin header for the 4-button board, 1 kΩ per line to A:4-A:7, common from switched KEY rail | Passive, no MCU (Lab's call in [stalk.md](stalk.md)) |

## Terminal blocks

| Block | Pos | Net | Cluster pin | Source on board |
|---|---|---|---|---|
| J1 Power in | 1 | VIN_12V | | Bench PSU + |
| | 2 | GND | | Bench PSU − |
| J2 Cluster A | 1 | BATT_12V | A:1 | P1, fused 2 A |
| | 2 | GND | A:2 | Board ground |
| | 3 | KEY_12V | A:3 | P5 switch, fused 1 A |
| | 4 | CAN1_H | A:15 | P3 |
| | 5 | CAN1_L | A:16 | P3 |
| | 6 | J1708_A | A:17 | P4 |
| | 7 | J1708_B | A:18 | P4 |
| J3 Cluster B | 1 | ACC_12V | B:23 | P5 switch, fused 1 A |
| | 2 | SGND | B:1 (or A:12) | Analog ground, star to GND |
| | 3 | FUEL | B:3 | Fuel sink |
| | 4 | AIR_FRONT | B:13 | DAC A |
| | 5 | AIR_REAR | B:14 | DAC B |
| | 6 | AIR_APP | B:2 | DAC D (P6) |
| J4 Stalk out (P10) | 1-4 | STALK_ENTER/ESC/UP/DOWN | A:4 / A:5 / A:6 / A:7 | 1 kΩ from stalk header |
| J5 Seat belt (P7) | 1 | BELT | C:3 | 2N7002 drain |
| J6 Key switch in (P5) | 1-2 | KEY_SW, GND | | Optional bench key switch |

## GPIO plan

Avoids strapping pins (0, 3, 45, 46), USB (19, 20), flash/PSRAM (26-37).
Existing firmware pins kept.

| GPIO | Net | Block |
|---|---|---|
| 1 | VIN_SENSE (ADC1, divider) | P5 |
| 2 | KEY_SENSE (ADC1, divider on A:3) | P5 |
| 4 | CAN_TX | P3 |
| 5 | CAN_RX | P3 |
| 6 | MARKER (test point) | P9 |
| 7 | VSS_OUT (header) | P9 |
| 8 | I2C_SDA (3.3 V side) | Analog |
| 9 | I2C_SCL (3.3 V side) | Analog |
| 10 | DAC_LDAC | Analog |
| 11 | KEY_SW_IN (pull-up, switch to GND) | P5 |
| 12 | KEY_EN | P5 |
| 13 | ACC_EN | P5 |
| 14 | BELT_EN | P7 |
| 15 | CAN_RS (high = standby) | P3 |
| 16 | J1708_DE (inverted TX copy, see note) | P4 |
| 17 | J1708_TX (UART1) | P4 |
| 18 | J1708_RX (UART1) | P4 |
| 19 / 20 | USB D− / D+ | P8 |
| 38-40, 42 | spare to header | |
| 41 | BUTTON | P9 |
| 43 / 44 | UART0 TX / RX (header) | P9 |
| 48 | RGB LED | P9 |

J1708 DE: the transceiver's DI is tied low, so the bus is driven only when
DE is high. UART1 TX is also routed to GPIO16, inverted, through the GPIO
matrix (one peripheral signal can drive several pins), so DE is high
exactly for the 0 bits. GPIO17 stays as plain TX for the logic analyzer.
Pull-down on DE.

## Not included

- CAN3 (A:10/A:22): radio bus, nothing on it for gauges.
- Other wired sensors (temps on B:9-B:15, suspension air B:6/B:7): no
  gauge needs them; faults are already cleared or harmless.
- Steering wheel buttons (C:22/C:25/C:30): PWM, not mapped.

## Next

1. Lab approves or drops each proposed block.
2. Pick parts per block, then schematic (KiCad).
3. Firmware stage 2 on this pinout.
