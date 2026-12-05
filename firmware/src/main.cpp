// J1708 <-> USB bridge for the stage 1 bench (docs/wiring.md).
//
// Bytes from the bus go to USB one frame at a time, unchanged, so
// tools/j1708_listen.py works on this board the same as on a USB-serial
// adapter. Bytes from the PC are gathered into a frame and sent on the bus
// once it has been idle long enough, with GPIO6 high while it goes out so the
// logic analyzer can line sweep frames up with the bus.
//
// A button between GPIO41 and GND (internal pull-up) reports to the PC only,
// never on the bus: each press sends the frame FE 7F <press number> <checksum>
// to USB, so j1708_listen.py and sweep_watch.py can log when you saw a change.
//
// A PC frame FE 7E <Hz low> <Hz high> <checksum> (MID 254, PID 126) is a local
// command, never put on the bus: it sets a 50% square wave on GPIO7 to drive a
// VECU's speed-sensor input (docs/vecu_bench.md). 0 Hz turns it off.
//
// The onboard RGB LED (GPIO48) shows J1708 health from frames with a good
// checksum in the last 3 s: red = none, yellow = traffic but not both the
// cluster (MID 140) and the VECU (MID 144), green = both. A button press
// flashes it blue.

#include <Arduino.h>

constexpr int kJ1708Tx = 17;     // UART1 TX -> XY-485 TXD
constexpr int kJ1708Rx = 18;     // UART1 RX <- XY-485 RXD
constexpr int kMarker = 6;       // logic analyzer CH4
constexpr int kTwaiTx = 4;       // SN65HVD230 CTX, unused until stage 2
constexpr int kButton = 41;      // press = GPIO41 to GND; the logic analyzer can clip here too
constexpr int kVss = 7;          // speed-sensor square wave out (VECU bench)
constexpr int kVssChannel = 0;   // LEDC channel for kVss
constexpr uint8_t kVssPid = 126; // PC -> bridge: FE 7E <Hz low> <Hz high> <checksum>
constexpr int kRgbLed = 48;      // onboard WS2812 (ESP32-S3-DevKitC-1 v1.0)
constexpr uint8_t kLedLevel = 24; // keep it dim
constexpr uint8_t kClusterMid = 140;
constexpr uint8_t kVecuMid = 144;
constexpr uint32_t kSeenMs = 3000;

constexpr uint8_t kButtonMid = 254;  // bench button frame: MID 254, PID 127, press number
constexpr uint8_t kButtonPid = 127;
constexpr uint32_t kDebounceMs = 30;
constexpr uint32_t kUsbQuietUs = 6000;  // keep a button frame clear of a bus frame for the PC's splitter

constexpr uint32_t kBaud = 9600;
constexpr uint32_t kBitUs = 1000000 / kBaud + 1;
constexpr size_t kMaxFrame = 21;

// J1708: a frame ends after 10 idle bit times, and a sender waits
// 12 + 2 * priority bit times of idle before it starts. Priority 5 leaves
// room for the cluster's own higher priority messages.
constexpr uint32_t kFrameEndUs = 10 * kBitUs;
constexpr uint32_t kBusAccessUs = (12 + 2 * 5) * kBitUs;
// The PC writes each frame in one go, so a short pause on USB ends it.
constexpr uint32_t kUsbFrameEndUs = 3000;

static uint8_t busFrame[64];
static size_t busLen = 0;
static uint32_t lastBusByteUs = 0;

static uint32_t lastUsbWriteUs = 0;
static uint8_t buttonSeq = 0;
static bool buttonPending = false;
static bool buttonWasDown = false;
static uint32_t buttonEdgeMs = 0;

static uint8_t pcFrame[kMaxFrame];
static size_t pcLen = 0;
static uint32_t lastPcByteUs = 0;

static uint32_t lastAnyMs = 0, lastClusterMs = 0, lastVecuMs = 0, flashUntilMs = 0;
static bool seenAny = false, seenCluster = false, seenVecu = false;
static int ledState = -1;

static bool recent(bool seen, uint32_t t) {
  return seen && millis() - t < kSeenMs;
}

// A chunk from the bus can hold several frames; note the MID of each one that checks out.
static void noteBusFrames(const uint8_t *data, size_t len) {
  size_t start = 0;
  uint8_t sum = 0;
  for (size_t i = 0; i < len; i++) {
    sum += data[i];
    if (sum == 0 && i > start) {
      uint32_t now = millis();
      seenAny = true;
      lastAnyMs = now;
      if (data[start] == kClusterMid) {
        seenCluster = true;
        lastClusterMs = now;
      } else if (data[start] == kVecuMid) {
        seenVecu = true;
        lastVecuMs = now;
      }
      start = i + 1;
    }
  }
}

// Only rewrite the LED when its colour changes: each write blocks for about 1 ms.
static void updateLed() {
  int state;
  if (millis() < flashUntilMs) {
    state = 3;
  } else if (!recent(seenAny, lastAnyMs)) {
    state = 0;
  } else if (recent(seenCluster, lastClusterMs) && recent(seenVecu, lastVecuMs)) {
    state = 2;
  } else {
    state = 1;
  }
  if (state == ledState) {
    return;
  }
  ledState = state;
  switch (state) {
    case 0: neopixelWrite(kRgbLed, kLedLevel, 0, 0); break;              // red
    case 1: neopixelWrite(kRgbLed, kLedLevel, kLedLevel / 2, 0); break;  // yellow
    case 2: neopixelWrite(kRgbLed, 0, kLedLevel, 0); break;              // green
    default: neopixelWrite(kRgbLed, 0, 0, kLedLevel); break;             // blue
  }
}

static void readBus() {
  while (Serial1.available()) {
    if (busLen < sizeof(busFrame)) {
      busFrame[busLen++] = Serial1.read();
    } else {
      Serial1.read();  // longer than any J1708 frame: noise, drop it
    }
    lastBusByteUs = micros();
  }
  if (busLen && micros() - lastBusByteUs >= kFrameEndUs) {
    Serial.write(busFrame, busLen);
    noteBusFrames(busFrame, busLen);
    lastUsbWriteUs = micros();
    busLen = 0;
  }
}

static void readPc() {
  while (pcLen < kMaxFrame && Serial.available()) {
    pcFrame[pcLen++] = Serial.read();
    lastPcByteUs = micros();
  }
}

static bool pcFrameReady() {
  return pcLen == kMaxFrame || (pcLen && micros() - lastPcByteUs >= kUsbFrameEndUs);
}

// Debounced press detection; a press is reported once, when the PC link is quiet.
static void readButton() {
  bool down = digitalRead(kButton) == LOW;
  if (down != buttonWasDown && millis() - buttonEdgeMs >= kDebounceMs) {
    buttonEdgeMs = millis();
    buttonWasDown = down;
    if (down) {
      buttonPending = true;
    }
  }
  if (buttonPending && busLen == 0 && micros() - lastUsbWriteUs >= kUsbQuietUs) {
    uint8_t frame[4] = {kButtonMid, kButtonPid, ++buttonSeq, 0};
    frame[3] = static_cast<uint8_t>(-(frame[0] + frame[1] + frame[2]));
    Serial.write(frame, sizeof(frame));
    lastUsbWriteUs = micros();
    buttonPending = false;
    flashUntilMs = millis() + 200;
  }
}

static bool busIdle() {
  return busLen == 0 && !Serial1.available() && micros() - lastBusByteUs >= kBusAccessUs;
}

static void setVss(uint32_t hz) {
  if (hz == 0) {
    ledcWrite(kVssChannel, 0);
  } else {
    ledcWriteTone(kVssChannel, hz);  // 50% duty
  }
}

// A whole, checksum-good FE 7E frame from the PC is the VSS command.
static bool handleLocalFrame() {
  if (pcLen != 5 || pcFrame[0] != kButtonMid || pcFrame[1] != kVssPid) {
    return false;
  }
  uint8_t sum = 0;
  for (size_t i = 0; i < pcLen; i++) {
    sum += pcFrame[i];
  }
  if (sum == 0) {
    setVss(pcFrame[2] | (pcFrame[3] << 8));
  }
  pcLen = 0;
  return true;
}

static void sendPcFrame() {
  digitalWrite(kMarker, HIGH);
  Serial1.write(pcFrame, pcLen);
  Serial1.flush();  // returns once the last stop bit is out
  digitalWrite(kMarker, LOW);
  lastBusByteUs = micros();
  pcLen = 0;
}

void setup() {
  // Hold CTX recessive so a wired SN65HVD230 can't jam CAN1.
  pinMode(kTwaiTx, OUTPUT);
  digitalWrite(kTwaiTx, HIGH);
  pinMode(kButton, INPUT_PULLUP);
  pinMode(kMarker, OUTPUT);
  digitalWrite(kMarker, LOW);
  ledcSetup(kVssChannel, 1000, 10);
  ledcAttachPin(kVss, kVssChannel);
  ledcWrite(kVssChannel, 0);  // off until the PC asks

  Serial.setTxTimeoutMs(0);  // don't stall when no PC is listening
  Serial.begin(115200);      // USB ignores the baud rate

  Serial1.setRxBufferSize(1024);
  Serial1.begin(kBaud, SERIAL_8N1, kJ1708Rx, kJ1708Tx);
  Serial1.setRxFIFOFull(1);  // hand over each byte at once, for idle timing
}

void loop() {
  readBus();
  readPc();
  readButton();
  updateLed();
  if (pcFrameReady() && !handleLocalFrame() && busIdle()) {
    sendPcFrame();
  }
}
