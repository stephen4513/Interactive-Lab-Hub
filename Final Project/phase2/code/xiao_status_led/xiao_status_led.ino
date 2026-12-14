// WakeFrame status light for a Seeed XIAO nRF52840 (plain or Sense).
// The Raspberry Pi sends one letter per line over USB serial (115200 baud):
//   M = monitoring      -> solid green
//   W = warning         -> solid yellow (red + green)
//   U = urgent / rest   -> fast flashing red
//   T = tracking lost   -> solid blue
//   O = off             -> all off
// If the Pi says nothing for 3 seconds, the light slowly blinks blue,
// so you can see at a glance that WakeFrame is not running.
#include <Arduino.h>
#include <Adafruit_TinyUSB.h>   // Serial on the Seeed nRF52 (non-mbed) board package

#if defined(LED_RED) && defined(LED_GREEN) && defined(LED_BLUE)
const int PIN_R = LED_RED, PIN_G = LED_GREEN, PIN_B = LED_BLUE;
#elif defined(LEDR) && defined(LEDG) && defined(LEDB)
const int PIN_R = LEDR, PIN_G = LEDG, PIN_B = LEDB;
#else
#error "This board does not define the XIAO RGB LED pins"
#endif

// The XIAO's RGB LED is active LOW: LOW turns a colour on.
const uint32_t SILENCE_MS = 3000;
char state = 'O';
uint32_t lastCommandMs = 0;
bool heardFromPi = false;

void setRgb(bool r, bool g, bool b) {
  digitalWrite(PIN_R, r ? LOW : HIGH);
  digitalWrite(PIN_G, g ? LOW : HIGH);
  digitalWrite(PIN_B, b ? LOW : HIGH);
}

void setup() {
  pinMode(PIN_R, OUTPUT);
  pinMode(PIN_G, OUTPUT);
  pinMode(PIN_B, OUTPUT);
  setRgb(false, false, false);
  Serial.begin(115200);
}

void readCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == 'M' || c == 'W' || c == 'U' || c == 'T' || c == 'O') {
      state = c;
      lastCommandMs = millis();
      heardFromPi = true;
    }
  }
}

void loop() {
  readCommands();
  const uint32_t now = millis();

  if (!heardFromPi || now - lastCommandMs > SILENCE_MS) {
    setRgb(false, false, (now / 1000) % 2 == 0);   // slow blue blink: waiting for the Pi
    delay(10);
    return;
  }

  switch (state) {
    case 'M': setRgb(false, true, false); break;                 // green
    case 'W': setRgb(true, true, false); break;                  // yellow
    case 'U': setRgb((now / 250) % 2 == 0, false, false); break; // flashing red (2 flashes per second)
    case 'T': setRgb(false, false, true); break;                 // blue
    default:  setRgb(false, false, false); break;                // off
  }
  delay(10);
}
