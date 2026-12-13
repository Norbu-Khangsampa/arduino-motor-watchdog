// Direct-serial motor controller (pairs with src/pi_motor_server.py)
//
// Protocol in : <1,speed> on, <1> on, <0> off, <H> heartbeat, <X> stop + release
// Protocol out: <motorOn,speed,pot> every 200 ms

unsigned long lastHeartbeatTime = 0;
unsigned long lastTelemetryTime = 0;
const unsigned long TELEMETRY_INTERVAL_MS = 200;

const int BUTTON_PIN = 2;
const int POT_PIN    = A0;
const int MOTOR_PIN  = 9;   // PWM

bool motorOn = false;
bool lastReading = HIGH;
bool buttonState = HIGH;
unsigned long lastChange = 0;
const unsigned long DEBOUNCE_MS = 30;

char rxBuffer[16];
int rxIndex = 0;
bool isRecording = false;   // true between '<' and '>'

int currentSpeed = 0;       // PWM 0-255
int lockedPotBaseline = 0;  // knob reading when the web took over
bool webOverride = false;   // true = web slider sets the speed, false = knob

// average 8 reads, the reading jumps around while the motor is running
int readSmoothedPot() {
  long sum = 0;
  for (int i = 0; i < 8; i++) {
    sum += analogRead(POT_PIN);
  }
  return (int)(sum / 8);
}

void setup() {
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(MOTOR_PIN, OUTPUT);
  analogWrite(MOTOR_PIN, 0);
  Serial.begin(9600);

  lockedPotBaseline = readSmoothedPot();
  currentSpeed = map(lockedPotBaseline, 0, 1023, 0, 255);
}

// button, same debounce idea as the Arduino Debounce example
void checkButton() {
  bool reading = digitalRead(BUTTON_PIN);
  if (reading != lastReading) {
    lastChange = millis();
  }

  if ((millis() - lastChange) > DEBOUNCE_MS && reading != buttonState) {
    buttonState = reading;
    if (buttonState == LOW) {
      motorOn = !motorOn;
      webOverride = false;  // a physical press always takes control back from the web
    }
  }
  lastReading = reading;
}

// serial from the Pi, packets look like <1,150>
void readSerial() {
  while (Serial.available() > 0) {
    char c = Serial.read();

    if (c == '<') {
      rxIndex = 0;
      isRecording = true;
    } 
    else if (c == '>' && isRecording) {
      rxBuffer[rxIndex] = '\0';
      isRecording = false;
      lastHeartbeatTime = millis();

      if (rxBuffer[0] == '1') {
        motorOn = true;
        webOverride = true; // web turned it on, so the watchdog is armed
      } else if (rxBuffer[0] == '0') {
        motorOn = false;
      } else if (rxBuffer[0] == 'X') {
        // server is shutting down: stop now and hand control back to the button/knob
        motorOn = false;
        webOverride = false;
      }

      // packet has a speed, e.g. <1,120>
      if (rxBuffer[1] == ',') {
        currentSpeed = atoi(&rxBuffer[2]); 
        currentSpeed = constrain(currentSpeed, 0, 255);
        webOverride = true;

        // set the new speed first, then save where the knob is
        if (motorOn) {
          analogWrite(MOTOR_PIN, currentSpeed);
        }
        lockedPotBaseline = readSmoothedPot();
      }
    }
    else if (isRecording) {
      if (rxIndex < 15) {
        rxBuffer[rxIndex] = c;
        rxIndex++;
      }
    }
  }
}

// knob: decides who sets the speed, and follows the knob when it's in charge
void followKnob(int potValue) {
  if (webOverride) {
    // only a real turn (> 75 counts) takes control back from the web, motor noise is smaller than that
    if (abs(potValue - lockedPotBaseline) > 75) {
      webOverride = false;
      lockedPotBaseline = potValue;
    }
  }

  // knob in charge: follow it, 12 count deadband so the speed doesn't flicker
  if (!webOverride) {
    if (abs(potValue - lockedPotBaseline) > 12) {
      currentSpeed = map(potValue, 0, 1023, 0, 255);
      lockedPotBaseline = potValue;
    }
  }
}

// telemetry every 200 ms
void sendTelemetry(int potValue) {
  if (millis() - lastTelemetryTime >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryTime = millis();

    Serial.print("<");
    Serial.print(motorOn);
    Serial.print(",");
    Serial.print(currentSpeed);
    Serial.print(",");
    Serial.print(potValue);
    Serial.println(">");
  }
}

// watchdog: in web mode, if nothing arrives from the Pi for 2 s, turn the motor off
void checkWatchdog() {
  if (webOverride && motorOn && (millis() - lastHeartbeatTime > 2000)) {
    motorOn = false;
    webOverride = false;
  }
}

void loop() {
  checkButton();
  readSerial();

  int potValue = readSmoothedPot();
  followKnob(potValue);

  // motor output
  if (motorOn) {
    analogWrite(MOTOR_PIN, currentSpeed);
  } else {
    analogWrite(MOTOR_PIN, 0);
  }

  sendTelemetry(potValue);
  checkWatchdog();
}
