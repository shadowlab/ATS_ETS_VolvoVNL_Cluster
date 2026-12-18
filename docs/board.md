# Driver board (framework)

The final host for the cluster: ESP32-S3-WROOM-1, CAN1, J1708 and the
analog gauge drivers, powered from the cluster's 12 V supply, with
pluggable terminal blocks for the harness wires and one USB-C port to the
PC. Not a debug board. This is the block plan and net list, **not a
schematic**. All blocks approved by Lab 2026-12-16; part numbers are
placeholders until parts are picked.

## Block diagram

```mermaid
flowchart LR
  VIN["12 V in<br/>(cluster supply)"] --> PROT["Input protection<br/>fuse, reverse FET, TVS"]
  PROT --> BUCK["Buck 12→5 V"]
  USB["USB-C<br/>(native USB: data + flashing)"] -- "VBUS" --> OR["5 V OR<br/>(Schottky)"]
  BUCK --> OR
  OR --> LDO["3.3 V LDO"]
  OR --> DAC
  LDO --> MCU
  MCU["ESP32-S3-WROOM-1"] -- "TWAI + Rs" --> CANX["CAN xcvr<br/>+120 Ω jumper"]
  MCU -- "UART1 (TX = DE)" --> J17["J1708 xcvr<br/>bias, filter, TVS"]
  MCU -- "I2C (shifted)" --> DAC["3× MCP4725 @ 5 V"]
  DAC -- "A, B" --> AIR["Air outputs<br/>1 kΩ series"]
  DAC -- "C" --> FUEL["Fuel sink<br/>MCP6002 + 2N7002"]
  KS["Key 12 V in<br/>(A:3 line)"] --> MCU
  KS --> STALK["Stalk passthrough<br/>4× 1 kΩ"]
  STALK --> JA
  MCU --> LED["RGBW status LED"]
  CANX --> JA["J1A/J1B Cluster A"]
  J17 --> JA
  KS --- JA
  VIN --- JA
  AIR --> JB["J2 Cluster B / C"]
  FUEL --> JB
```

Cluster power (A:1 battery, A:3 key, B:23 ACC) stays on Lab's own supply
and key switch. The board takes the always-on 12 V (same feed as A:1) for
itself, shares ground (A:2), and takes the key-switched 12 V (A:3 line) to
sense key on/off and to feed the stalk buttons.

**5 V OR:** buck output and USB VBUS each go through a Schottky diode to
one 5 V rail, so either powers the board and neither back-feeds the other.
Firmware can be flashed over USB with the 12 V off. The buck is set a
little high (~5.4 V) to make up for the diode drop, since the DAC
reference is the 5 V rail.

## Rules the hardware has to allow

From the bench ([plan.md](plan.md#3-esp32-s3-firmware-stage-1-done),
[messages.md](messages.md), [analog.md](analog.md)):

- CAN1 and J1708 both needed. Engine heartbeat runs at all times while
  the cluster is on.
- CAN silent (no ACKs) while the cluster is off: firmware reads the key
  sense line (A:3, not the board's own 12 V) and holds the CAN transceiver in standby.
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
| Analog | Decided | 3× MCP4725 (SOT-23-6) at VDD 5 V (ref = VDD), BSS138 I2C shifter. U7 0x60 (A0T, A0 low), U9 0x61 (A0T, A0 high), U10 0x62 (A1T, A0 low) | [analog.md](analog.md#drive-hardware) |
| Air out | Decided | U7 → 1 kΩ → B:13 front air, U9 → 1 kΩ → B:14 rear air | Drives the two air needles from the game |
| Fuel out | Decided | MCP6002 at 5 V, B:3 on +in, U10 on −in, drives 2N7002 gate; drain B:3, source B:1 | Polarity per PR #16 |
| Air link | Decided | JP2 2-pin header + shunt on GPIO10 (10 kΩ pull-up, shunt to GND) | Shunt on: firmware writes the front air value to both air DACs (ATS has one air value). Open: each gauge gets its own value |
| Terminals | Decided | 3.81 mm pluggable, right-angle PCB headers + plugs | Labels = cluster pin numbers |
| Seat belt | Decided | C:3 tied to ground (belt latched), always | Lamp off at any speed; GND position on J2 |
| Status LED | Decided | OPSCO SKC6812RGBW-WS (5050, RGBW, on hand) on GPIO48, VDD = 5 V rail through a 1N4148W (~4.4 V) | 32-bit GRBW frames: firmware needs the RGBW mode (e.g. NeoPixel `NEO_GRBW`). Check the pin order against its datasheet. Shows: running/no game data, all good, key off (CAN quiet), fault (bus-off, cluster silent, PC link lost) |
| Input | Decided | 12 V in: 0.5 A polyfuse, series Schottky (reverse protection), SMBJ18A TVS | Board draws ~0.1 A at 12 V, so a diode is simpler than a P-FET |
| Power | Decided | Adjustable buck set to ~5.4 V, Schottky OR with USB VBUS, 3.3 V LDO (600 mA) | 5 V rail ≈ 5.1 V after the diode, so the DAC still reaches 4.89 V (180 psi). On USB alone ≈ 4.7 V, about 170 psi max, fine for flashing |
| CAN | Decided | SN65HVD230 (3.3 V), Rs pin on a GPIO, 120 Ω + jumper, CAN TVS | Rs high = standby: hardware "CAN quiet" |
| J1708 | Decided | 3.3 V RS-485 xcvr (THVD1450 / MAX3485 class), DI = GND, RE = GND, DE = UART TX inverted; 4.7 kΩ bias A up / B down; SAE J1708 RC filter; SM712 TVS | Replaces the CD4069 auto-direction chip. Pull-down on DE keeps the bus free at boot |
| Key sense | Decided | KEY_12V terminal (A:3 line): divider + clamp into an ADC pin | Firmware knows key on/off |
| Battery lamp | Decided | C:7 (alternator "I") pulled to KEY_12V through 1 kΩ, fixed (not game-controlled) | Lamp off whenever the key is on (PR #33) |
| Stalk | Decided | 5-pin header for the 4-button board: common = KEY_12V through a 100 mA polyfuse, KEY1-4 → 1 kΩ each → A:6 / A:7 / A:5 / A:4 | Passive, no MCU ([stalk.md](stalk.md#bench-stalk-board)). Buttons dead with key off, as on the bench |

Dropped: key/ACC switches (Lab has a key switch), third air output on B:2,
seat belt FET, debug headers and test points.

## Terminal blocks (3.81 mm)

| Block | Pos | Net | Cluster pin | Source on board |
|---|---|---|---|---|
| J1A Power (4) | 1 | VIN_12V | A:1 feed | Board power in (always-on 12 V) |
| | 2 | GND | A:2 | Board ground (also the 12 V supply −) |
| | 3 | KEY_12V | A:3 line | Key sense + stalk common |
| | 4 | BATT_LAMP | C:7 | 1 kΩ (R27) to KEY_12V: battery lamp off with key on |
| J1B Data (4) | 1 | CAN1_H | A:15 | CAN |
| | 2 | CAN1_L | A:16 | CAN |
| | 3 | J1708_A | A:17 | J1708 |
| | 4 | J1708_B | A:18 | J1708 |
| J2 Cluster B / C (5) | 1 | SGND | B:1 (or A:12) | Analog ground, star to GND |
| | 2 | FUEL | B:3 | Fuel sink |
| | 3 | AIR_FRONT | B:13 | DAC A |
| | 4 | AIR_REAR | B:14 | DAC B |
| | 5 | GND | C:3 seat belt | Board ground |
| J3 Stalk out (4) | 1-4 | STALK_ENTER / ESC / UP / DOWN | A:4 / A:5 / A:6 / A:7 | 1 kΩ from stalk header |

The board does not pass 12 V through to the cluster: A:1 and VIN_12V both
land on Lab's supply, A:3 and KEY_12V both on the key switch output.

## GPIO plan

Avoids strapping pins (0, 3, 45, 46), USB (19, 20), flash/PSRAM (26-37).
CAN and J1708 RX keep the current firmware pins.

| GPIO | Net | Block |
|---|---|---|
| 0 | BOOT button | MCU |
| 1 | KEY_SENSE (ADC1) | Key sense |
| 4 | CAN_TX | CAN |
| 5 | CAN_RX | CAN |
| 8 | I2C_SDA (3.3 V side) | Analog |
| 9 | I2C_SCL (3.3 V side) | Analog |
| 10 | AIR_LINK (JP2, low = front air drives both) | Analog |
| 15 | CAN_RS (high = standby) | CAN |
| 17 | J1708_DE (UART1 TX, inverted) | J1708 |
| 18 | J1708_RX (UART1 RX) | J1708 |
| 19 / 20 | USB D− / D+ | USB |
| 48 | RGB LED | Status |

J1708 DE: the transceiver's DI is tied low, so it drives the bus only while
DE is high. UART1 TX is inverted in the UART (`uart_set_line_inverse`), so
GPIO17 is high exactly for the 0 (dominant) bits. RE is tied low, so the
firmware hears its own frames for collision checks.

## Build and sourcing

- Parts from DigiKey or Mouser; LCSC only to compare price and stock.
- Bare boards from OSH Park, hand assembled. 2-layer is enough: 6/6 mil
  trace/space, 10 mil drill, 5 mil annular ring, 1.6 mm, 1 oz
  ([OSH Park services](https://docs.oshpark.com/services)). $5/sq in for
  3 boards, so ~70 × 50 mm (5.4 sq in) is ~$27.
- Hand-solderable packages: 0805 passives, SOT-23, SOIC-8. One exception:
  the USB-C receptacle (fine pitch, flux and drag solder). The ESP32 module's bottom ground pad needs hot air, or a
  ring of vias so it can be soldered from the back.
- Keep the ESP32 antenna at a board edge with no copper under it (Wi-Fi
  unused, but the module expects it).

## Draft parts list

MPNs to check for stock before ordering. Passives 0805 unless noted.
The ICs, protection parts and connectors are in
[board_bom.csv](board_bom.csv) with alternates, ready for DigiKey's
BOM Manager or Mouser's BOM tool (columns: Qty, Manufacturer, MPN).
Passives and the buck inductor get added after the schematic.

DigiKey stock 2026-12-16 (Lab's list, full BOM incl. passives): all 45
lines in stock, $60.14 for one board (LED on hand, not included). Swaps made
after the first check: AP63200WU-7 (0 until Feb 2027) -> TPS54202DDCR,
1N4148W-7-F (0) -> 1N4148W-E3-08, Phoenix 7-pos (backorder) -> two 4-pos.

Mouser 2026-12-16 (same list): $52.41 + ~$4.72 tariff, but backordered:
ESP32-S3-WROOM-1-N8, USBLC6-2SC6, TPS54202DDCR, SN65HVD230DR, THVD1450DR,
BZT52C3V3-7-F. PESD1CAN,215 is NRND there (alternate SM24CANB-02HTG).
LCSC 2026-12-16 (same list, for comparison): $52.28, inflated by a
39-piece minimum on TL3342F160QG ($19). No USB4105-GF-A (suggests SHOU HAN
TYPE-C 16PIN 2MD(073), C2765186, different footprint). Backordered:
IN-PI554FCH, Phoenix 1803293. Everything else in stock and cheaper.

Order from DigiKey.

| Block | Part | MPN | Package | Qty |
|---|---|---|---|---|
| MCU | ESP32-S3 module, 8 MB flash, no PSRAM | ESP32-S3-WROOM-1-N8 | Module | 1 |
| MCU | Tactile switch (BOOT, RESET) | any 6 × 3.5 mm SMD | SMD | 2 |
| USB | USB-C receptacle, USB 2.0, 16-pin | GCT USB4105-GF-A | SMD + THT stakes | 1 |
| USB | ESD array for D+/D− | ST USBLC6-2SC6 | SOT-23-6 | 1 |
| USB | CC pull-downs | 5.1 kΩ | 0805 | 2 |
| Input | Polyfuse 0.5 A hold | Littelfuse 1812L050 class | 1812 | 1 |
| Input | Reverse-protection Schottky, 40 V 2 A | SS24 / B240A | SMA | 1 |
| Input | TVS, 18 V standoff | Vishay SMBJ18A-E3/52 | SMB | 1 |
| Power | Buck 4.5-28 V in, 2 A, adjustable | TI TPS54202DDCR (alt. Diodes AP63200WU-7) | SOT-23-6 | 1 |
| Power | Buck inductor | per TPS54202 datasheet at 5.4 V out | ~5 × 5 mm | 1 |
| Power | OR Schottky, 1 A | B130 / SS14 class | SMA | 2 |
| Power | 3.3 V LDO 600 mA | Diodes AP2112K-3.3TRG1 | SOT-23-5 | 1 |
| CAN | Transceiver 3.3 V with Rs pin | TI SN65HVD230DR | SOIC-8 | 1 |
| CAN | CAN bus TVS | Nexperia PESD1CAN,215 | SOT-23 | 1 |
| CAN | Termination 120 Ω + solder jumper (closed) | 120 Ω | 1206 | 1 |
| J1708 | RS-485 transceiver 3-5.5 V | TI THVD1450DR | SOIC-8 | 1 |
| J1708 | Bus TVS (−7/+12 V) | Semtech/Littelfuse SM712 | SOT-23 | 1 |
| J1708 | Bias A up to 5 V / B down to GND | 4.7 kΩ | 0805 | 2 |
| J1708 | DE pull-down | 10 kΩ | 0805 | 1 |
| Analog | 12-bit I2C DAC (0x60/0x61) | Microchip MCP4725A0T-E/CH | SOT-23-6 | 2 |
| Analog | 12-bit I2C DAC (0x62) | Microchip MCP4725A1T-E/CH | SOT-23-6 | 1 |
| Analog | I2C level shift + pull-ups | BSS138 + 4× 10 kΩ | SOT-23 | 2 |
| Analog | Air series resistors | 1 kΩ | 0805 | 2 |
| Analog | Dual op-amp (fuel sink) | Microchip MCP6002-I/SN | SOIC-8 | 1 |
| Analog | Fuel sink MOSFET | 2N7002 | SOT-23 | 1 |
| Key sense | Divider 100 kΩ / 22 kΩ, 3.3 V zener clamp, 100 nF | BZT52C3V3 | SOD-123 | 1 set |
| Battery lamp | C:7 pull-up | 1 kΩ | 1206 | 1 |
| Stalk | Polyfuse 0.12 A hold | Bourns MF-NSMF012-2 | 1206 | 1 |
| Stalk | Series resistors 1 kΩ, 0.25 W | 1 kΩ | 1206 | 4 |
| Stalk | Header to 4-button board | 1×5, 2.54 mm | THT | 1 |
| Status | RGBW LED (on hand, not ordered), VDD from 5 V via a diode so 3.3 V data is valid | OPSCO SKC6812RGBW-WS + Vishay 1N4148W-E3-08 | 5050 | 1 |
| Terminals | 3.81 mm right-angle header + plug, 4-pos (J1A, J1B, J3) | Phoenix 1803293 + 1803594 | THT | 3 |
| Terminals | Same series, 5-pos (J2) | Phoenix 1803303 + 1803604 | THT | 1 |

## Not included

- CAN3 (A:10/A:22): radio bus, nothing on it for gauges.
- Other wired sensors (temps on B:9-B:15, suspension air B:6/B:7, brake
  application air B:2): no gauge on this cluster needs them.
- Steering wheel buttons (C:22/C:25/C:30): PWM, not mapped.

## Next

1. Draft schematic in [hardware/vnl_board](../hardware/vnl_board/) (KiCad,
   PDF alongside): Lab reviews and runs ERC.
2. Re-check the passives and L1 on DigiKey (added to board_bom.csv).
3. 2-layer layout for OSH Park.
3. Firmware stage 2 on this pinout.
