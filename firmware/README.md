# Firmware

ESP32-S3 firmware, built with PlatformIO (Arduino framework). Pins follow
[docs/wiring.md](../docs/wiring.md).

## Stage 1: J1708 bridge

`src/main.cpp` turns the board into a J1708 ↔ USB bridge for the sweeps,
while the CANable does all CAN1 work.

- **Bus to PC:** each frame from the XY-485 (GPIO18) goes to USB as it
  arrived, so `tools/j1708_listen.py --port COMx` works as with a USB-serial
  adapter.
- **PC to bus:** write one whole frame (MID, data, checksum) per write. The
  board waits for the bus to be idle (22 bit times, J1708 priority 5) and
  sends it on GPIO17, holding GPIO6 high while it goes out.
- **Button:** a push button between GPIO41 and GND (internal pull-up, 30 ms debounce). Each press sends the PC one frame, `FE 7F <press number> <checksum>` (MID 254, PID 127), never onto the bus. `j1708_listen.py` shows it as `BUTTON pressed`; `sweep_watch.py` logs the candidate being sent in `buttons.csv`; `tools/button_test.py` checks it. Clip analyzer CH5 to GPIO41 to see presses on a capture too.
- GPIO4 (SN65HVD230 CTX) is held high, so a wired transceiver stays recessive.

Use the board's native USB port (often labelled USB, not COM or UART). The
baud rate set on the PC side is ignored. If the XY-485 echoes what it sends,
those frames come back to the PC too.

## Stage 2: stalk buttons (planned)

The 5D rocker board drives A:4-A:7 itself at +12 V
([docs/stalk.md](../docs/stalk.md#5d-rocker-board)), so the firmware needs
nothing for the menus. Optional, each through a PC817:

- Inputs: SET and RST (pressed = low, internal pull-up, debounce).
- Outputs: one per cluster input (Enter, Esc, Up, Down), high = pressed;
  release within 60 s or the cluster stores PSID 47-50 FMI 12.

GPIOs to be chosen when this is built; keep clear of the pins in
[docs/wiring.md](../docs/wiring.md#esp32-s3).

## Builds and flashing

GitHub Actions builds every PR and push that touches `firmware/`. Each merge
to main publishes a release (`fw-build-<run>`), and `fw-v*` tags publish a
versioned one. The newest main build is always at
<https://github.com/shadowlab/ATS_ETS_VolvoVNL_Cluster/releases/latest/download/vnl-bridge.bin>,
a merged image to write at 0x0.

On the PC, [`tools/flash_ci.ps1`](../tools/flash_ci.ps1) downloads, flashes
and listens for 10 seconds:

```
.\flash_ci.ps1 -Port COM7          # latest release
.\flash_ci.ps1 -Port COM7 -Pr 7    # a PR's build
```

The script uses esptool from Python if it's installed. Otherwise it downloads
esptool's standalone Windows build once into `%LOCALAPPDATA%\vnl-bridge`,
because `pip install esptool` needs a C compiler on very new Pythons.

By hand: `python -m esptool --chip esp32s3 --port COM7 write_flash 0x0 vnl-bridge.bin`.
