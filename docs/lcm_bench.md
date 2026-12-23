# LCM bench

**Result (2026-12-15):** turn signals, high beam and dash lighting are FF25
(ID `0CFF2537`) from the LCM, SA 0x37. FF25 alone works without the LCM; byte
map in [messages.md](messages.md).

Goal: find the turn signal and high beam messages by logging what a real
light control module sends to the cluster, as was done with the VECU
([vecu_bench.md](vecu_bench.md)). LCM = A27, MID 216, P/N 20976406-03
(with pigtails). Pins are from the Volvo VN wiring
diagram 20758328 issue 07, sheets GA and GB (Lighting control 1/2 and 2/2).
Match each pigtail wire by its printed code.

![LCM bench wiring](images/wiring_lcm.svg)

## LCM pins

| LCM pin | Wire code | Function | Bench |
|---|---|---|---|
| A1, A9, A16, D2, D15, D19 | F49A1, F08A1, F05A1 (F17A1 on Lab's harness), F16A1, F18A1, F10A1 | Battery feeds LCM1-6 (fuses F08, F10, F16, F18, F05, F49) | +12 V always on, one 3 A fuse |
| C1 | F15E5 | F15 key feed | key +12 V (same as cluster A:3) |
| A3 | F58A3 | F58 feed, also the headlamp switch supply | key +12 V |
| A21 | X03DA12 | Ground | bench ground |
| D9 | X03DA8 | Ground | bench ground |
| C16 / C13 | J1939HN2 / J1939LN2 | CAN1 H / L | cluster A:15 / A:16 |
| C17 / C18 | J1587HN6 / J1587LN6 | J1587 + / − | cluster A:17 / A:18 |
| C12 | PC12A1 | Stalk S02:10 (beam) | button to ground |
| B13 | PB13A1 | Stalk S02:11 | button to ground |
| B16 | PB16A1 | Stalk S02:12 (turn) | button to ground |
| B17 | PB17A1 | Stalk S02:13 (turn) | button to ground |
| B4 / B10 | PB4A1 / PB10A1 | Headlamp switch S01:2 / S01:1 (switches +12 V) | key +12 V through 1 kΩ, one jumper each |
| D21 | PD21A1 | Output to cluster A:21 (unlabeled, likely dimming) | cluster A:21, optional |

Stalk common S02:14 is ground (X03DA5). Every other LCM pin (lamp and relay
outputs, wiper circuits C5/C10/C11/A14, trailer park B7) stays open.

## Run

1. Ring out every wire by code, then power up with the heartbeat running
   (`telltale_step.py` sitting at any step, or `can_wake.py`).
2. Log CAN1 and J1708 for a minute idle, then hold each stalk button (and
   each with headlamps on) for ~10 s, noting the times.
3. Diff the logs: frames from the LCM that change with a button are the
   turn signal / high beam candidates. Replay them without the LCM to confirm.

## Connector photos

Module side, pins as moulded (the harness plug is the mirror image). Lab's
harness has F17A1 on A16 (diagram: F05A1); it is still a battery feed.

| A | B |
|---|---|
| ![LCM connector A](images/harness/lcm_A.jpg) | ![LCM connector B](images/harness/lcm_B.jpg) |
| **C** | **D** |
| ![LCM connector C](images/harness/lcm_C.jpg) | ![LCM connector D](images/harness/lcm_D.jpg) |
