# Tools

PC-side scripts for the bench. Install with `pip install -r requirements.txt`
(Python 3.9 or newer).

| Script | What it does |
|---|---|
| `can_selftest.py` | Checks the CANable, with or without the cluster: opens it, loops frames back through it, tests sending, and checks whether anything on CAN1 ACKs |
| `can_listen.py` | Logs CAN1 and summarizes each source and PGN, with Requests (0xEA00) and Address Claimed (0xEE00) decoded; `--live` for a table that updates in place; error frames counted and explained |
| `can_send.py` | Sends one PGN on repeat, for hand tests and waking the cluster |
| `j1708_listen.py` | Logs J1708/J1587 frames from a USB-serial adapter or the ESP32 bridge on the XY-485; `--send` repeats a frame of your own onto the bus; `--vss` steps the bridge's GPIO7 speed-sensor output |
| `j1708_selftest.py` | Checks the J1708 wiring through the ESP32 bridge: listens for valid frames and the cluster (MID 140), then sends test frames and looks for an echo |
| `la_capture.py` | Captures with the 8-channel logic analyzer through sigrok-cli, saves a PulseView file, and decodes J1708 to CSV; `selftest` checks it through the ESP32 bridge with no cluster |
| `flash_ci.ps1` | Flashes the ESP32-S3 J1708 bridge from a CI build and logs J1708 for a few seconds ([firmware/](../firmware/README.md)) |
| `button_test.py` | Checks the ESP32's GPIO41 "I saw a change" button reaches the PC once per press |
| `sweep_crosscheck.py` | Finds sweep candidates that changed the cluster's own CAN/J1708 traffic, from the logs, without the camera |
| `can_wake.py` | Plays a simulated truck: engine and VECU heartbeats (FF02 road speed from SA 11 with `--kmh`), key-on, VECU address cycling; `--extra` adds frames (DEF: `--extra "FE56:00:7D 41"`); `--log` records the bus; `--replay`, `--replay-set`, `--replay-skip`, `--replay-sweep`, `--sweep-values` play back and sweep a logged VECU ([VECU replay](#vecu-replay)) |
| `relay_latch_test.py` | Heartbeat on, latches the parking brake lamp (`90 46 FF`), key cycles A:3 through the USB relay, asks if it cleared: does a key cycle on A:3 clear latched lamps |
| `telltale_step.py` | Hand test of lamps: heartbeat with the engine FEC0-FEFF fill, `80/90/E8 2C C0` and `88 31 00` in the background (keeps SID 200/201/235 and the ABS lamp clear), sends one plan step at a time (`telltale_plans/`; CAN steps take PGN and SA lists, e.g. `can_groups`), you type what lit; answers in `telltales/<plan>.csv`, resumable |
| `sweep_watch.py` | J1939 or J1587 sweep, with engine heartbeat and a bus check first; camera, bus watch or the GPIO41 button catch changes; logs hits |
| `canbus.py`, `j1939.py`, `j1587.py` | Shared helpers; `canbus.py` opens the CAN adapter, including candleLight on Windows |
| `test_*.py` | Offline checks: `python -m unittest test_tools test_canbus test_selftest test_j1708_selftest test_la_capture test_sweep_watch test_sweep_crosscheck test_button test_telltale_step` |

## Self-test without the cluster

Check the CANable and the PC side with nothing wired to it. Leave the
CANable's 120 Ω jumper as it is.

```
python can_selftest.py --interface gs_usb --channel 0
```

With candleLight on the CANable 2.0 it prints:

```
gs_usb timing: BR: 250_000 bit/s, SP: 85.00%, BRP: 34, TSEG1: 16, TSEG2: 3, SJW: 3, ...
[PASS] Open: gs_usb 0 at 250000 bit/s
[WARN] Loopback: the firmware took the frames (echoes came back) but didn't loop them back. ...
[INFO] Bus: silent for 2 s (expected with the cluster unplugged or off)
[INFO] Bus: sent the test frame, but the firmware doesn't report bus errors ...
```

That's as far as this adapter can go without a second CAN node. The
CANable 2.0's candleLight build (STM32G4) lists loopback and listen-only
but always runs the controller in normal mode, and has no bus error
reporting, so the WARN and INFO are expected. What the run does prove is
the driver, libusb, the bit timing, and frames going to the CANable and
coming back over USB. Other candleLight adapters (STM32F0/F4/G0) loop back
and report errors, and pass both steps.

- **Open fails:** the driver or libusb, see
  [CANable 2.0 on Windows](#canable-20-on-windows-candlelight).
- **Loopback FAIL, or no echoes:** USB or firmware. Try another cable and
  USB port, then reflash candleLight.

Then try the live view, which should open, show a header with zero frames,
and close cleanly with Ctrl+C:

```
python can_listen.py --interface gs_usb --channel 0 --live
```

When the cluster is powered on CAN1, run the self-test again. The bus step
should now say it heard frames and that the cluster answered the request,
which proves wiring, termination and bitrate both ways. Since this
firmware can't report errors, a wiring fault shows as silence instead:
check termination (about 60 Ω across A:15/A:16 with power off, see
[wiring](../docs/wiring.md)), swapped H/L, and the bitrate. On adapters that
do report errors, "traffic but error frames" points at the same things.

## Logic analyzer (Lonely Binary 8-channel)

It's a 24 MHz FX2 analyzer, which sigrok drives with its `fx2lafw` driver.
PulseView is the viewer and `la_capture.py` drives `sigrok-cli` for logs.

1. Install **PulseView** and **sigrok-cli** from sigrok.org (Downloads,
   the Windows installers for each; the PulseView one includes Zadig).
2. Plug in the analyzer, open **Zadig** (Start menu, sigrok folder), choose
   Options > List All Devices, select the analyzer and install **WinUSB**.
   The first time sigrok talks to it, it reloads its firmware and shows up
   as a new USB device ("fx2lafw"); if the next step finds nothing, run
   Zadig again and give that one WinUSB too.
3. Check it's seen:

```
python la_capture.py scan
```

It should list an `fx2lafw` device with channels D0–D7. The board's CH0–CH7
are sigrok's D0–D7, the same numbers as in
[docs/wiring.md](../docs/wiring.md#logic-analyzer-8-channels).

### Self-test without the cluster

With the ESP32-S3 running the J1708 bridge firmware on its native USB port,
clip D2 to GPIO17, D4 to GPIO6 and the analyzer's GND to the ESP32's GND.
Nothing else needs to be wired. Then:

```
python la_capture.py selftest --bridge COM7
```

It sends ten J1587 frames through the bridge while capturing for three
seconds and expects:

```
[PASS] Analyzer found: fx2lafw - ...
[PASS] Captured 3 s at 2m (..., opens in PulseView)
[PASS] J1708 TX (D2): all 10 frames decoded intact
[PASS] Marker (D4): 10 pulses, every frame inside one
```

That proves the driver, the capture and decode chain, the ESP32's UART at
9600 and its sweep marker. If TX decodes nothing, check the clips and the
COM port; if the marker fails, check D4 on GPIO6.

### Capturing

```
python la_capture.py capture --seconds 30 --out first_power.sr --log first_power_la.csv
python la_capture.py decode first_power.sr
```

The CSV has every J1708 frame on TX (D2) and RX (D3), with times from the
start of the capture and a `marker` column for frames sent under the sweep
marker. Open the `.sr` in PulseView to look at the waveforms: add a UART
decoder on D3 at 9600 8N1 for J1708, and in stage 2 a CAN decoder on D1 at
250 kbit/s. The default 2 MHz sample rate gives 8 samples per CAN bit; raise
it with `--samplerate 4m` if CAN decoding looks unreliable.

### J1708 frames in PulseView

PulseView's UART decoder shows J1708 as loose bytes. The third-party
[sr-j1708](https://github.com/TruckHacking/sr-j1708) decoder (MIT) stacks on
it and splits them into J1708 messages. To install it on
Windows:

1. Download the repo as a zip (Code > Download ZIP).
2. Make a folder `j1708` in
   `C:\Program Files\sigrok\PulseView\share\libsigrokdecode\decoders`
   and put the zip's `__init__.py` and `pd.py` in it (Windows asks for admin
   rights).
3. Restart PulseView.

To use it, add a UART decoder with RX on D3, 9600 baud, 8N1, LSB first.
Then open that decoder's menu, choose Stack Decoder and pick J1708. It only
reads the UART's RX line, so for the frames the ESP32 sends add a second
UART with RX on D2 and stack another J1708 on that. `la_capture.py` doesn't
need it, since it does its own J1708 decoding.

## First power-up session

With the CANable 2.0 on CAN1 (A:15/A:16) and a USB-serial adapter on the
XY-485 (A:17/A:18), run both listeners in separate windows, then power the
cluster as in [docs/pinout.md](../docs/pinout.md#first-power-up):

```
python can_listen.py --interface gs_usb --channel 0 --poke --log first_power_can.csv
python j1708_listen.py --port COM6 --log first_power_j1708.csv
```

That's for candleLight firmware on the CANable (see
[CANable 2.0 on Windows](#canable-20-on-windows-candlelight)); with slcan
firmware use `--interface slcan --channel COM5` instead.
After a minute, Ctrl+C prints a summary. `--poke` asks every node to claim
its address; run `can_listen.py` again with `--live` to watch
each PGN's bytes change in place (bytes that just changed are highlighted,
sources gone quiet are dimmed). Error frames are printed and counted either
way, on adapters that report them (the CANable 2.0's candleLight doesn't). To open a log in SavvyCAN, name it `.asc` instead of `.csv`.

If the bus stays silent, first check the cluster is on it at all, with the
cluster powered:

```
python can_selftest.py --interface gs_usb --channel 0
```

`[PASS] ACK: all 12 test frames went out` means the cluster is ACKing, so the
wiring, termination and bitrate are right and it just isn't talking. `[WARN]
ACK: only 3 of 12` means nobody ACKed. Run it once with CAN H/L unplugged to
see that "nobody" number on your adapter; the check counts the CANable's
transmit echoes, since the CANable 2.0 reports no bus errors.

Then give the cluster something to hear (it has no ignition pin, so it may
wait for an engine ECU), while logging what comes back:

```
python can_listen.py --interface gs_usb --channel 0 --send "F004:00:FF FF FF 40 1F FF FF FF" --send-period 0.01 --log eec1.csv
```

That's EEC1 at 1000 rpm, so the tach should move. Repeat `--send` for more
frames. On Windows only one program can open a gs_usb CANable at a time, so
use `--send` rather than `can_send.py` in a second window, which fails with
"Access denied".

To check the J1708 wiring on its own, with the bridge firmware on the ESP32's
native USB port and the cluster powered:

```
python j1708_selftest.py --port COM7
```

`[PASS] Listen` with `[PASS] Cluster: MID 140` proves A/B polarity, the
XY-485's power and bias, RXD to GPIO18 and 9600 baud. Garbage bytes (`FAIL`)
point at A/B swapped or no bias, and silence at power or wiring; the messages
say what to check. The echo step sends three harmless test frames and looks
for them coming back. An auto-direction XY-485 often doesn't echo, so no echo
is only information. Use `--no-cluster` with the cluster off.

To make the cluster hear something on J1708 while logging what it says, add
`--send`. The frame is the MID and data as hex, and the checksum is added:

```
python j1708_listen.py --port COM11 --send "80 BE 40 1F" --send-period 0.1 --log j1708_send.csv
```

That's MID 128 (engine) with PID 190 (engine speed) set to 0x1F40. It goes
through the ESP32 bridge firmware, which puts each frame on the bus once it's idle.

Save the logs, and copy what the cluster requested into
[docs/messages.md](../docs/messages.md).

## CANable 2.0 on Windows (candleLight)

candleLight firmware makes the CANable a native USB device instead of a COM
port, which python-can reaches through its `gs_usb` interface.

1. Flash candleLight with the CANable updater (canable.io/updater), if it
   still runs slcan.
2. In [Zadig](https://zadig.akeo.ie/), choose Options > List All Devices,
   select the CANable (it shows as a gs_usb or candleLight device) and
   install the **WinUSB** driver.
3. `pip install -r requirements.txt`. This brings in `libusb-package`,
   which supplies the libusb DLL. Without it the scan reports
   "Devices found: 0".
4. Run any tool with `--interface gs_usb --channel 0`:

```
python can_listen.py --interface gs_usb --channel 0 --log first_power_can.csv --quiet
```

The tools work out the bit timing from the clock the device reports and
print it. On the CANable 2.0 (170 MHz) at 250 kbit/s that's BRP 34, TSEG1
16, TSEG2 3, SJW 3, an 85% sample point. python-can's own choice of 87.5%
can't be hit at that clock, which is where "No suitable bit timings found"
comes from. Use `--sample-point` to aim elsewhere, or `--fclk` if a device
reports no clock.

If Python crashes with an access violation when a tool exits, look for a
stray `libusb-1.0.dll` next to `python.exe` (or anywhere else on PATH) and
remove or rename it, so only the copy from `libusb-package` gets loaded.

## VECU replay

`can_wake.py --log` records every frame heard; with a real VECU on the bus
and `--vecu none` that is the VECU's traffic ([docs/vecu_bench.md](../docs/vecu_bench.md)).
Then, VECU unplugged:

```
python can_wake.py --interface gs_usb --channel 0 --replay vecu_can.csv
```

sends every SA 11 frame from the log at its logged id and period (most common
payload). `--replay-sa` picks another source.

- `--replay-set "FEF1:F3 00 32 10 00 FF 00 FF"` replaces one PGN's payload.
- `--replay-skip FF02,FEF1` leaves PGNs out (to find the minimum set, or
  because the heartbeat already sends them).
- `--replay-sweep FF2B:2` steps that byte through 00-FF, `--sweep-step` s per
  value, then restores it; `PGN:*` sweeps every byte that isn't FF.
  `--sweep-values 00,20,40` sends only those values.

Run `j1708_listen.py --port COM11 --log ... --send "90 2C C0" --send-period 0.5`
alongside, and press the GPIO41 button when something changes; presses land
in its log with wall-clock times that line up with the sweep's status lines.

## Camera sweep

`sweep_watch.py` sends each candidate frame for a second, watches the
cluster, and records anything that changes. Use `--camera none`: bus watch
plus the GPIO41 button. The PC camera mode below (DroidCam over USB) still
works but glare gives false hits.

Setup:

1. Mount the phone square to the cluster and dim the room or hood the
   cluster so the lighting stays steady.
2. In DroidCam, lock exposure, white balance and focus once the cluster is
   lit. Keep the phone plugged in, and turn off screen timeout and battery
   optimization for DroidCam.
3. With the cluster powered and idle, mark areas that change on their own
   (clock, blinking icons). Drag a box around each, Enter after each, Esc
   when done. They're saved to `ignore.json`.

```
python sweep_watch.py pick --camera 0
python sweep_watch.py preview --camera 0
```

In the preview, wave a hand or flip a switch to check that changes get a
red box and the change reading goes over the hit level. Raise
`--pixel-threshold` or `--min-area` if it triggers on noise.

To tune it before you can switch a lamp yourself, use a lit lamp you can
cover. A lamp going dark is as big a change as one lighting up:

1. Frame the cluster tightly and mask everything outside its face (desk,
   screens) in `pick`, so the change reading is about the cluster.
2. Leave `preview` alone for a minute and note the highest "change" value
   you see. That's the noise floor.
3. Cover the smallest lit lamp with a fingertip or a bit of tape and note
   the reading.
4. Set `--min-area` between the two, nearer the noise floor. A false hit is
   one click to ignore in `review.html`, a missed lamp is lost work, so lean
   sensitive. The default `--pixel-threshold` of 30 is fine for bright lamps.

Lock exposure and white balance in DroidCam first, or a change in
automatic exposure looks like a change in the whole picture.

Mark the LCD's clock when you `pick` (it changes every minute), plus any
lamp that blinks on its own. Only one program can open the CANable at a time
on Windows, so close `can_listen.py` before a sweep.

Both buses are proven both ways (see
[docs/messages.md](../docs/messages.md)), and engine data alone doesn't move
the needles. A good order, at about 1.5 s per candidate:

1. **J1708, MID 128 and 144 (about 25 minutes):** every PID from 00 to FD,
   filled with 00 and FF. The ESP32 bridge must be on `--port`.

```
python sweep_watch.py sweep --transport j1708 --port COM11 --camera 0 --mids 80,90 --pids 00-FD --fills 00,FF
```

   The data is one byte below PID 128, two bytes up to 191, and a length of
   2 plus two bytes above that. PIDs 254 and 255 are skipped.

2. **CAN, Volvo proprietary range from a few sources (about 40 minutes):**
   PGNs FF00 to FFFF from the engine (00) and body (21) addresses, plus 0B.

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --pgns FF00-FFFF --sources 00,0B,21 --payloads 00,FF
```

3. **The same range from the rest (about 25 minutes):** sources 03 and 31. Leave out
   17: that's the cluster's own address, and sending as it can upset the
   address claim.

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --pgns FF00-FFFF --sources 03,31 --payloads 00,FF
```

If the cluster needs to hear an engine to stay awake, add
`--background F004:00:FFFFFF401FFFFFFF` (repeatable, CAN only) to keep
sending a frame through the whole run.

Every sweep with a CAN sender (CAN sweeps, or J1708 sweeps with `--wake`) first runs a bus check: it asks the cluster for its address claim, sends a tach change, and (with `--j1708-port` or a J1708 sweep) pauses the engine frames to see the cluster's fault report change. The sweep only starts if it passes; `--ignore-check` sweeps anyway, `--no-check` skips it, `--check-only` runs just the check. The engine heartbeat is now on by default for CAN sweeps (`--no-wake` turns it off) and starts 5 s before the first candidate, since the cluster ignores other frames until it hears an engine. For a J1708 sweep add `--wake --interface gs_usb --channel 0` and the CANable sends it while the serial port sweeps. `--wake` runs can_wake's whole engine heartbeat underneath the sweep (the
frames that bring the tach, oil, coolant and check-engine lamp to life,
2026-11-03), so a sweep can look for gauges that only work with the engine
"running", like the speedometer. Fill with a mid-range byte rather than 00/FF,
which read as zero or "not available" for most gauges:

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --wake --pgns FF00-FFFF --sources 27,00 --payloads 40
```

**Bus watch.** Besides the camera, a sweep watches what the cluster itself
sends: its CAN frames (SA 17) always, and its J1708 output too with
`--j1708-port COM11` (close j1708_listen first; the port can only be open
once). Before the sweep it listens for `--learn` seconds (default 30) and
ignores whatever changes on its own, like the clock. After that, any cluster
output that changes or appears while a candidate is sent counts as a hit:
a fault code clearing, the odometer (FEC1, PID 245) starting to count, a new
PGN. The hit's `bus` column (and review.html) says what changed. An output
that triggers three hits is treated as noise from then on. `--camera none`
sweeps on the bus watch alone; `--no-bus-watch` turns it off. Use
`--dwell 2` or more so slow outputs (the fault list repeats about every
1.1 s) get a chance to change:

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --wake --j1708-port COM11 --pgns FF00-FFFF --sources 27,00 --payloads 40 --dwell 2
```

**Check first.** `--check` sends something we know works before the long
run: with `--wake`, EEC1 at `--check-rpm` (default 2000) instead of the wake's
1000 for 6 s, so the tach jumps. It reports frames sent, send errors and
cluster frames heard, whether the camera saw the tach move (if not, it's out
of view or under an ignore area), and what the bus watch saw. Then it
tests the bus watch on two reactions we know the cluster makes: it asks for
the cluster's address claim on CAN (answered at once), and, with
`--j1708-port` and `--wake`, pauses the engine frames until the cluster's
J1708 fault report shows SID 200, then waits for it to clear (up to about
35 s each way). On FAIL it asks
before starting the sweep. `--check-only` runs just the check:

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --wake --j1708-port COM11 --check-only
```

Each run gets a folder under `sweeps/`. Open its `review.html` to see every
hit with before and after pictures, mark it confirmed or ignored, add a
note, and export the marks to CSV. Stop with Ctrl+C at any time, and rerun
with `--out <that folder>` to pick up where it left off.

To find which bit of a hit does what, sweep it one bit at a time:

```
python sweep_watch.py sweep --interface gs_usb --channel 0 --camera 0 --pgns FF23 --sources 21 --payloads 00 --bits
```

Copy confirmed results into [docs/messages.md](../docs/messages.md).

### Marking what you see with the button

With a button on GPIO41 (see firmware/README.md) and the J1708 bridge
connected, press it whenever a lamp or needle changes. A sweep prints
`BUTTON #n: sending ... for x s, before that ...` and appends the same to
`buttons.csv` in the sweep folder; a lamp usually reacts a moment after the
send that caused it, so look at the candidate before the one on the wire too.
Test the button on its own first: `python button_test.py --port COM7 --presses 5`.

### Second opinion without the camera

A sweep also writes `windows.csv` (start and end time of every candidate).
A sweep holds its own bus (the CANable, or the J1708 serial port), and
neither can be opened twice. So log the *other* bus: during a CAN sweep run
`j1708_listen.py --port COM6 --log j1708.csv` (the cluster's fault list
rides on J1708), and during a J1708 sweep run `can_listen.py --log can.csv`.
Keep it running for the whole sweep, then:

    python sweep_crosscheck.py sweeps/run1 --j1708 j1708.csv
    python sweep_crosscheck.py sweeps/run1 --can can.csv

It lists candidates during which the cluster's fault list or status
messages changed, a message appeared that is otherwise never sent, or bad
frames showed up. Other signals worth trying: a phone recording sound
(chimes, relay clicks), and bisecting a range that gave an unclear result.

With the logic analyzer on a J1708 sweep (`la_capture.py capture --log x_la.csv`
running alongside), no clock sync or `windows.csv` is needed: the frames the
sweep sent show up on the TX line and mark each candidate.

    python sweep_crosscheck.py --la x_la.csv

No camera? `sweep_watch.py sweep ... --camera none` just sends the
candidates and writes `tried.csv` and `windows.csv`, so a logic analyzer or
bus log plus `sweep_crosscheck.py` can find the hits instead.

### If the picture is wrong

Run `python sweep_watch.py cameras`. It saves a snapshot from every camera
number and driver into `cameras/`, so you can see which number is the phone.
A solid orange or gray picture is usually DroidCam's placeholder, which it
shows when the phone isn't streaming: open the DroidCam app on the phone and
connect from the DroidCam PC client first. For USB, the phone needs Developer
options with **USB debugging** turned on and the "Allow USB debugging?" prompt
accepted, or the PC client lists no devices. On Windows, if a number shows the
right camera in one driver but not another, pass that driver, for example
`--backend dshow`.

If the phone is mounted upside down or sideways, add `--rotate 180` (or 90
or 270) to `pick`, `preview` and `sweep`. Use the same value for all three,
since the ignore areas are saved in the turned picture's coordinates.

You can also skip the virtual webcam and read the phone's own stream. Close
the DroidCam PC client, then use the address the phone app shows:
`--camera http://<phone-ip>:4747/video`.
