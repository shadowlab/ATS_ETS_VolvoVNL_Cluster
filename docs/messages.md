# Messages

What the cluster reads for each gauge and lamp, found on the bench. Engine
values come from SA 0x00 on J1939; VECU values (road speed, LCD fields,
cruise) from SA 0x11; turn signals and high beam from the LCM, SA 0x37.

PGN/SPN and PID numbers are standard SAE assignments from memory, not checked
against the paid SAE documents.

| Gauge or light | J1939 (PGN, SPN) | J1587 PID | In ATS telemetry |
|---|---|---|---|
| Tachometer | EEC1 61444 (0xF004), SPN 190 | 190 | Yes |
| Speedometer | Volvo FF02 (0x0CFF0211) from SA 0x11, bytes 5-6, 1/256 km/h LE; **confirmed** (below). CCVS1 SPN 84 ignored | 84 ignored | Yes |
| Coolant temperature | ET1 65262 (0xFEEE), SPN 110 | 110 | Yes |
| Oil pressure | EFL/P1 65263 (0xFEEF), SPN 100 | 100 | Yes |
| Battery voltage | VEP1 65271 (0xFEF7), SPN 168; LCD readout exists, source (VEP1 or own supply) unconfirmed | 168 | Yes |
| Odometer | The cluster keeps its own and sends VDHR (0xFEC1) itself; not checked whether it counts with FF02 speed | 245 (sent by the cluster) | Yes |
| DEF level | AT1T1I 65110 (0xFE56), SPN 1761, byte 1 0.4 %/bit; **confirmed, from SA 00 alone** | n/a | Yes (AdBlue) |
| Parking brake, cruise | Cruise: CCVS1 65265 from SA 0x11, **confirmed** (below) | Parking brake: MID 144 PID 70, **confirmed** (below) | Yes |
| Check engine / stop lamps | DM1 65226 (0xFECA) from SA 00, lamp bits, **confirmed** (below) | n/a | Partly |
| Engine brake level (LCD lower area) | Volvo FF2B (0x0CFF2B11) from SA 0x11 byte 2: (Off)/(1)/(2)/(3)/(B); **confirmed** (below) | MID 144 PID 40 (below) | Yes |
| RNDM gear box | Not found, parked (see [Left](#left)) | n/a | Yes |
| Battery (charge) lamp | Wired: C:7 alternator "I" input, +12 V through 1 kΩ = off (2026-12-16, [pinout.md](pinout.md)) | n/a | No |
| Seat belt lamp | Wired input C:3 (comes on with speed while C:3 is open) | n/a | No |
| Diff locks | Wired switch inputs C:10/C:11, out of scope | n/a | No |
| Fuel level, air pressures | Analog on connector B ([analog.md](analog.md)) | 96, 117, 118 | Yes |
| Airbag (SRS) | n/a: the SRS module (A15) is on J1587 only | MID 232 PID 44 (`E8 2C ..`), see below | No |
| Turn signals, hazard | LCM FF25 (0x0CFF2537) from SA 0x37, byte 1 2-bit fields (idle 03 C0 FF FF FF FF CC FF): bits 6-5 right, bits 4-3 left; 01 = normal flash, 10 = fast flash (bulb-out rate); hazard = both. **Confirmed** without the LCM | n/a | Yes |
| High beam | FF25 byte 2 bits 2-1 = 01 (C0 -> C1). **Confirmed** | n/a | Yes |
| Dash illumination | FF25 byte 7 bits 2-1 = 01 (CC -> CD) full bright; byte 8 bits 8-7 = 01 (FF -> 7F) night mode. Other FF25 bits: nothing | n/a | Partly |

## Confirmed on the bench

| Date | Bus | Message | Effect |
|---|---|---|---|
| 2026-10-29 | J1708 | `80 80 F5 8C` and `80 00 F5` (MID 128 asks MID 140 for PID 245) | Cluster answers PID 245 every ~2.1 s instead of 10 s: sending on J1708 works |
| 2026-11-03 | CAN | `can_wake.py` heartbeat: EEC1 (0xF004, SA 0x00, prio 3, 20 ms), ET1, EFL/P1, DM1 (lamps off) from SA 0x00, VEP1 + CCVS1 from SA 0x27 | Tach, oil pressure and coolant gauges move, check engine lamp goes out. Tach follows EEC1 at 500, 1000, 1500, 2000, 3000 rpm. Speedo stays at 0 |
| 2026-11-03 | J1708 | `90 46 FF` (MID 144, PID 70, data FF) | Parking brake lamp on |
| 2026-11-03 | J1708 | `90 47 FF` (MID 144, PID 71, data FF) | White "i" lamp on |
| 2026-11-25 | J1708 | `90 2C C0` (MID 144, PID 44 warning lamps off) every 0.5 s, running before an A:3 cycle | SID 201 (VECU lost) goes inactive, then leaves the fault report. MID 140 DTC guide: SID 201 = "PID 44 missing >30 s" |
| 2026-12-04 | CAN | Real-VECU replay (`can_wake.py --replay vecu_can.csv`, SA 0x11) with FF02 `0CFF0211` bytes 5-6 = road speed, 1/256 km/h, low byte first (`FC 81 01 FE 00 50 00 FF` = 80 km/h) | **Speedo follows** (80 and 160 km/h checked); seat belt lamp comes on when moving. Real VECU sends `00 FE` (error) |
| 2026-12-04 | CAN | FF02 alone from SA 0x11 (replay of the other VECU frames off; J1708 `90 2C C0` running) | Speedo follows. `can_wake.py` now sends FF02 with `--kmh` (default VECU SA 11) |
| 2026-11-30 | J1708 | `90 46 00`, `90 47 00` | P and "i" lamps off again |
| 2026-12-15 | CAN | FF25 alone from SA 0x37 (1 s or 100 ms), LCM unplugged | Turn arrows, high beam and dash lighting follow; arrows show even with A:3 off. The real LCM sends FF25 about every 1 s and on change, plus `18D0FF37` `FA FF..` every 5 s (not needed) |
| 2026-12-16 | Wire | C:7 to +12 V (A:3) through 1 kΩ or 100 Ω | Battery lamp off at 0 and 700 rpm (~0.25 mA). Open, C:7 floats near supply and the lamp stays on |

The cluster holds the last value it got (P still on 30 s after the send
stopped); sending `00` turns the lamp off, no power cycle needed. `90 48 80`
lights nothing (the sweep hit on it was a carryover).

Single bits (2026-11-30, each cleared with `00`):

| PID | Bits that light a lamp | Lamp | Nothing |
|---|---|---|---|
| 70 (`46`) | `80` (bit 8; J1587 parking brake set) | P | `01`-`40` |
| 71 (`47`, J1587 idle shutdown timer status) | `01`, `02`, `04` (any of bits 1-3) | White "i" + LCD: `01` "Idle Shutdown", `02` "Idle Shutdown Occurred", `04` "Idle Shutdown Cancelled" | `08`-`80` |
| 72 (`48`) | none | | `01`-`80` |

DM1 from SA 00 (2026-11-30), byte 1 lamp bits, every 1 s, air inputs at
~80 psi. Fault SPN 100 FMI 1 (oil pressure low) in bytes 3-6 unless noted.
Each lamp goes off again when DM1 returns to `00`.

| Byte 1 | Lamp field | Lamp | LCD |
|---|---|---|---|
| `40` | MIL | Yellow engine | |
| `10` | Red stop | STOP | Oil pressure message |
| `04` | Amber warning | None of its own | Oil pressure message; with no fault code, "check engine" fault message |
| `01` | Protect | White "i" | |

The yellow CHECK box stays on whenever a DID message is unacknowledged (here
the "Airbag" message from SID 235, airbag ECU MID 232 lost).

Airbag ECU (MID 232), 2026-11-30: `E8 2C C0` every 0.5 s, then an A:3 cycle,
clears the "Airbag" message (SID 235). Its PID 44 lamp bits (no airbag lamp
of its own; each also shows the airbag warning on the LCD):

| `E8 2C` data | Lamp |
|---|---|
| `C0` | All off |
| `C1` (red stop) | STOP |
| `C4` (amber) | Yellow CHECK box |
| `D0` (protect) | White "i" |
| `D5` (all) | White "i" |

PID 44 from MID 144 or 128 lights nothing (VECU and engine lamps come from
J1708 PIDs 70/71 and DM1).

Found by group tests and mapped bit by bit (2026-11-30; J1587 names from
the standard, not checked). Each holds its last value; `00` clears.

| MID, PID | Data | Effect |
|---|---|---|
| 136 ABS, 49 (`31`) ABS control status | bits 2-1 = `01` | ABS lamp on; other bits/`00`/`FF` off. On from power-up until PID 49 is heard (telltale_step.py sends `88 31 00`) |
| 136 ABS, 151 (`97`) ATC control status | byte 1 bits 2-1 = `01` with any other bit set (`01 01`, `11 00`, `41 00`); `01 00` alone: nothing (2026-12-16) | TCS lamp |
| | byte 1 `04` | White "i", LCD "Traction" message |
| 136 ABS, 209 (`D1`) trailer ABS status | `02` + byte 1 bits 2-1 = `01` with any other bit set (`02 01 01`, `02 05 00`); `02 01 00`: nothing (2026-12-16) | Trailer ABS lamp |
| 128 engine, 45 (`2D`) inlet air heater status | `01` / `04` | Glow plug (wait to start) lamp (heater 1 / heater 2) |
| | `02` / `08` | LCD "Inlet air heater #1 / #2 error" |
| 144 VECU, 40 (`28`) engine retarder switches | bits 5-3 = level 1-7 (`04`=1, `08`=2, `10`=4) | LCD engine brake "(OFF) (level)" |
| | bit 1 (`01`) with a level, e.g. `55` | LCD "(ON) (5)"; `01` alone shows nothing |
| 130 transmission, PIDs 80-BF all at once, `55 55` | | CHECK box, LCD retarder temperature over limit (not repeated in groups of 16) |
| 130 transmission, 120 (`78`) retarder oil temperature, 2 F/bit | `AA` (340 F) | CHECK box, LCD "retarder temp high 340F"; `64` (200 F) and `8C` (280 F) nothing |
| 128 engine, 97 (`61`) water in fuel | bit 8 (`80`) | CHECK box, LCD "Water in fuel"; bits 1-7 nothing |

Nothing from MID 216 (lighting) with `55` or `FF`, nor the other ranges.

CAN standard PDU2 (std_groups, std_narrow):

| PGNs | Fill | Result |
|---|---|---|
| FE56 AT1T1I from SA 00 (alone, with the heartbeat) | `55` | DEF gauge a little over 3/4; cluster's PID 278 (page 2 PID 22) FMI 9 goes inactive. Rest of FE40-FE7F: nothing |
| FEF8 TRF1 from SA 03 | `55` | CHECK box, LCD "Sump Temp High" 750-765F (`AA`: 0F); cluster's PID 177 FMI 9 goes inactive |
| FEF1 CCVS1 from SA 11 only, byte 4 bits 2-1 cruise active (SPN 595) | `01` / `00` | LCD "CC" / "CC off". Set speed (byte 6), enable, brake, clutch, set/coast/resume/accel switches: nothing. From SA 27 or 00: nothing |
| FD7C DPFC1 from SA 00 | `55` | LCD "REGEN in Progress" |
| FD40-FD7F | `AA` | LCD "Parked REGEN Required Now Engine in Derate" (likely FD7C too) |

No other lamp from FC00-FEFF.

Real VECU 21720493-P02 on the bench (2026-12-04, SA 0x11 / MID 144, engine
frames from `can_wake.py --vecu none --rpm 700`):

| Bus | Frame | Rate | Data |
|---|---|---|---|
| CAN | CCVS1 18FEF111 | 100 ms | `f3 00 fe 10 00 ff 00 ff` (speed 0xFE00 = error) |
| CAN | TSC1 0C000011 (to SA 00) | 10 ms | `ef ff ff af ff ff ff ff` |
| CAN | FF02 0CFF0211 | 10 ms | `fc 81 01 fe 00 fe 00 ff` |
| CAN | FF2B 0CFF2B11 | 50 ms | `c7 c0 cf ff fb df ff ff` |
| CAN | FF3C 0CFF3C11 | 100 ms | `cf ff ff ff 00 df c0 ff` |
| CAN | FFA1 18FFA111 | ~0.5 s | rotating stored DTC list (SPN 70, 84, 91, 558, 2623, 2970) |
| CAN | FFBA 1CFFBA11, AMB 18FEF511 | slow | `f2 13 ff..`, `ff ff ff 00 fe ff ff ff` |
| J1708 | `90 2c c4` PID 44 | ~2 s | amber: DID "Maintenance Required Vehicle ECU" |
| J1708 | PIDs 85, 65 block, 150; PID 254 to MIDs 127/136/185 | | |
| J1708 | MID 128 PID 190/110 | | VECU relays the engine CAN data onto J1708 |

The VECU never reported a speed: a square wave on B:6 (0-200 Hz, also through
a key cycle), fake TECU ETC1/ETC2 and fake ABS EBC2 changed no frame. Replay
sweep of its log, VECU unplugged (FF02/FF2B/FF3C, every non-FF byte, 0.3 s per
value, 2026-12-04):

| Byte swept | Logged value | Presses at | Likely |
|---|---|---|---|
| FF02 byte 6 | FE (bytes 5-6 `00 FE`) | 03 → D3, every ~10 | road speed (confirmed above) |
| FF02 byte 2 | 81 | 7B → FF, every ~16 | status field, upper nibble |
| FF2B byte 2 | C0 | 15 → C5, every ~32 | LCD engine brake level (below) |

FF2B byte 2 bits 8-6 (replay, rest of byte 00), 2026-12-07: `010` = "(1)", `011` = "(2)", `100` = "(3)", `101` = "(B)" in the lower LCD area; `000`, `001`, `110` (real VECU's C0), `111`: nothing there; `01` (bits 8-6 `000`, bit 1 set) = "(Off)"; bits 5-2 alone, and C1-D0: nothing. LCD "Neutral Secured is not detected" during the whole replay, whatever this byte holds; comes from FF2B byte 5 bits 4-3 (real VECU `FB`, bits `10` = error): `01` (`F7`, or `04` with the rest 0) or `11` (`FF`) clears it; `00` and `10` show it. Bytes 1 and 3 (00, single bits, FF): no change. can_wake.py heartbeat sends FF2B `C7 <brake> CF FF F7 DF FF FF` from SA 11 every 50 ms; `--engine-brake none|off|1|2|3|b` = C0/01/40/60/80/A0; confirmed without the replay ("(2)" lower left, no Neutral message).

## Tried without effect

- Priority and period of VECU frames (`rate`, 2026-12-08): FF02 and FF2B from SA 11 work at priority 3 or 6 and at 10 ms to 1 s. FF02 all `AA` = speedo at max; FF2B all `AA` = "(B)" + Neutral message, all `55` = "(1)". Not why earlier FFxx sweeps found nothing.
- `mask` (2026-12-08): FF02 + FF2B `AA` plus FF00-FF7F from SA 11 `AA`, 16 at a time and all at once: speedo max and "(B)" every step, so no SA 11 PGN cancels them (the "nothing" in can_next 15 and vecu_fast 1 is unexplained). No new lamp.
- SA 11 FF00-FFFF fill `00` (priority 3, 50 ms, 16 PGNs a step, FF02/FF2B real): no lamp. Bytes the real VECU sends as FF (FF2B 4/7/8, FF3C 2/3/4/8, FF02 8) = `00`/`55`/`AA`, and the real FF3C: no change.
- Speedo, all 0 (it reads only FF02 from SA 11): CCVS1 from every SA (odometer unchanged too), TCO1 (SA EE), EBC2 (SA 0B), ETC1/ETC2 (SA 03), alone and all at once; J1587 PID 84 from MIDs 128, 136, 144; J1708 PIDs 00-FD of MIDs 128 and 144 fill 40; FF00-FFFF fill 40 from SA 11, 27, 00; EF17/EFFF from SA 11, first byte 00-FF.
- VECU address sweep, SA 0x01-0xFD with `can_wake.py --vecu sweep`: SID 201 never changed.
- J1708 PID 195 clear-all `AC C3 03 8C 00 C0`: no response, codes unchanged. PID 195 with data `FF FF` from MID 128 or 144 gets a PID 196 reply (`<MID> 01 e2`); it does not clear the codes.
- J1708 sweeps, MID 128 and 144, PIDs 00-FD, data 00 and FF: only the lamps above. No needle response reported.
- J1708 sweep, MID 144, PIDs 00-7F, single-bit data 01-80: only PIDs 70-72 changed a lamp.
- DM1 red stop from SA 27, amber from SA 0B and 03, all lamps from every SA 01-FD: no new lamp. Only the engine's (SA 00) DM1 lamps count.
- Lighting Data FE40 and Lighting Command FE41 (fill 55, every SA and SA 00), OEL FDCC (fills 55, 11, 22, every SA): no turn signal or high beam.
- DM1 from SA 00 (amber) for SPN 168 FMI 1/18, 167 FMI 1/18, 3353 FMI 1, 1761 FMI 1/17/18: CHECK box + LCD "Check Engine Fault" only, no battery or DEF lamp. DM1 SPN 1761 from SA 3D: nothing. FE56 level 5% and 0% (SA 00 + 01): no DEF lamp. FE56 from SA 00 at 5% with byte 5 SPN 5245 values 0-7 and SPN 5246 values 1-7: nothing.
- Battery lamp (wired, C:7) at 700 rpm with VEP1 charging/battery 14.2 V from SA 27 and 00, J1587 PIDs 167/168 14.2 V from MID 128 and 144: stays on.
- Proprietary B FF00-FFFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31 (64 PGNs x 8 SAs at once, every 1 s), fills 55, AA, FF: no lamp. Reboots come from SA 00 only: FF00, FF01, FF02 (any fill tried), not FF03-FF0F; SAs 03, 0B, 11, 1E, 21, 27, 31 never reboot it; after a reboot the LCD shows "J1939 Communication Error" and the CHECK box, which stay while the gauges follow the heartbeat again, also across A:3 cycles. The cluster's fault list then holds SID 200 FMI 9 (engine data link, count frozen at 129), and at key-on it asks MID 128 for PID 98. `80 2C C0` (MID 128 PID 44, lamps off) every 0.5 s plus an A:3 cycle clears it, as `90 2C C0` does for SID 201. telltale_step.py sends it in the background. Sending CAN while A:3 is off (no ACKs, adapter queue stalls) then waking the cluster sets SID 200 FMI 9 again; send only while the cluster is heard. After SA 00 has sent FEC0-FEFF (std_groups step 4), SID 200 FMI 9 sets about 18 s after every later key-on while those PGNs are missing (before that step a key-on stayed clean); telltale_step.py now sends them from SA 00, all FF, every 1 s; with that, a full std_groups run had no SID 200. Which PGN of the block matters is not narrowed yet.
- Proprietary A EF17 and EFFF from SAs 00, 03, 0B, 11, 1E, 21, 27, 31, fills 55, AA, FF: nothing.
- J1708 groups (all PIDs of a range at once, fills 55/AA/FF): MIDs 142, 146, 223, 232: nothing; MID 216 fills 55/AA/FF/01: nothing; fill AA on MIDs 144, 136: nothing new.
- Bus-watch hits on PIDs 0x2C, 0x2F, 0x36 and 0xC3 were the cluster's own fault counts and diagnostic replies.
- FF01/FF02 from SA 00 with fill 40 reboot the cluster too.
- The DID Non-Driving menu locks only on engine rpm > 0, not on speed or the parking brake.

## Left

- RNDM gear box: PARKED. Blank for every VECU byte (FF2B bytes 1-3, 5, 6; FF3C bytes 1, 5-7), ETC2/ETC1/ETC7 with fills and with real values from SA 03/05/06 (`gear`, `gear2`; `gear6` 2026-12-22), FF00-FFFF and EF17/EFFF from 03/05/06 (fills 00/01/11/44/55/AA), MID 223 (GSCM) and MID 130 presence, PIDs 162/163, all J1587 PIDs pages 1+2 of both, PID 254 to MID 140, TC1 from 05/06 (`gear3`), EF00 to DA 17/FF (`gear4`), every PDU1 PGN to DA 17 (`gear5`), TP RTS/CTS and BAM (`tp_probe.py`, no answer). The cluster never asks MID 130 for anything and logs no transmission-lost fault. Only hit: MID 130 PIDs 00-7F `FF` = retarder temperature (PID 120). Volvo bulletin 431-03 lists "gear selector display information" between the TCM (MID 130) and the cluster ([data_links.md](data_links.md#signals-per-ecu)). Only option left: log a real I-Shift TECU.
- Low-DEF lamp: not from FE56 levels or SPNs 5245/5246, nor DM1 SPN 1761.
- Odometer: CCVS1 speed doesn't move it. Check whether it counts with FF02 speed running.
- Supply voltage: the LCD can show it (Lab, 2026-12-23); whether it reads VEP1 or its own supply is unconfirmed.
- Ask the cluster for Component ID (PGN 0xFEEB) and Software ID (0xFEDA): `can_send.py --pgn EA00 --sa F9 --da 17 --data "EB FE 00" --period 0`.

Out of scope (Lab): wired telltales (diff locks C:10/C:11, switch S08/S09; fifth wheel/lift axle B:28/C:8; air filter C:5; A:21), hill start assist, reverse lamps.

## J1939 notes (from memory, not the paid spec)

| Item | Detail |
|---|---|
| Parking brake | CCVS1 (0xFEF1) SPN 70, byte 1 bits 4-3 (01 set). Not PGN 0xFE6E (wheel speed) |
| Road speed | CCVS1 bytes 2-3, 1/256 km/h (standard; this cluster reads FF02 from SA 11 instead) |
| Key / battery | VEP1 (0xFEF7): SPN 168 bytes 5-6, SPN 158 keyswitch bytes 7-8, 0.05 V/bit (13.8 V = `14 01`) |
| Air pressure | AIR1 (0xFEAE) SPN 1087/1088, 8 kPa/bit; the cluster sends it itself because its air sensors are analog |
| Oil pressure | EFL/P1 (0xFEEF) byte 4, 4 kPa/bit |
| Extended frames | All CAN here is 29-bit; ESP32 CAN firmware must set `.extd = 1` |

From the Volvo P2 car cluster project (VolvoDIM): other CAN IDs do not carry
over, but sending every partner frame continuously and power-cycling the
cluster between tries do.
