// 4-state motor controller with a 2 s communication watchdog
// (pairs with src/serial_bridge.py + src/mqtt_dashboard.py)
//
// Protocol in : <1,speed> web override, <1> on, <0> off, <H> heartbeat
// Protocol out: <state,speed,pot> every 200 ms, state = 0..3
//               #STOP,<ms> once per watchdog trip: ms from the last packet
//               received to the moment motor PWM is set to 0 (stop-time test).
//               serial_bridge.py ignores it because it has no < > framing.

enum SystemState {
  STATE_MANUAL_OFF,     // 0: motor off
  STATE_MANUAL_ON,      // 1: motor on, knob sets the speed
  STATE_WEB_OVERRIDE,   // 2: motor on, web slider sets the speed (watchdog armed)
  STATE_FAULT_LOCKOUT   // 3: heartbeat timed out, motor off until the button is pressed
};

SystemState currentState = STATE_MANUAL_OFF;

const int BUTTON_PIN = 2;
const int POT_PIN    = A0;
const int MOTOR_PIN  = 9;

unsigned long lastTelemetryTime = 0;
unsigned long lastHeartbeatTime = 0;
unsigned long lastChange = 0;
const unsigned long DEBOUNCE_MS = 30;

bool lastReading = HIGH;
bool buttonState = HIGH;

char rxBuffer[16];
int rxIndex = 0;
bool isRecording = false;

int currentSpeed = 0;
int lockedPotBaseline = 0;

bool stopPending = false;   // set when the watchdog trips, cleared once #STOP is reported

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

// button, same debounce idea as the Arduino Debounce example.
// returns true once per press
bool checkButton() {
  bool buttonJustPressed = false;
  bool reading = digitalRead(BUTTON_PIN);
  if (reading != lastReading) {
    lastChange = millis();
  }
  if ((millis() - lastChange) > DEBOUNCE_MS && reading != buttonState) {
    buttonState = reading;
    if (buttonState == LOW) {
      buttonJustPressed = true;
    }
  }
  lastReading = reading;
  return buttonJustPressed;
}

// serial from the Pi: <1,speed>, <1>, <0> or <H>
void readSerial(int potValue) {
  while (Serial.available() > 0) {
    char c = Serial.read();
    if (c == '<') {
      rxIndex = 0;
      isRecording = true;
    } 
    else if (c == '>' && isRecording) {
      rxBuffer[rxIndex] = '\0';
      isRecording = false;
      lastHeartbeatTime = millis();  // any complete packet counts as a heartbeat

      // web on/off is ignored while locked out, only the button clears it
      if (currentState != STATE_FAULT_LOCKOUT) {
        if (rxBuffer[0] == '1') {
          if (rxBuffer[1] == ',') {
            currentSpeed = constrain(atoi(&rxBuffer[2]), 0, 255);
          }
          lockedPotBaseline = potValue;
          currentState = STATE_WEB_OVERRIDE;
        } 
        else if (rxBuffer[0] == '0') {
          currentState = STATE_MANUAL_OFF;
        }
      }
    } 
    else if (isRecording && rxIndex < 15) {
      rxBuffer[rxIndex++] = c;
    }
  }
}

// state machine: sets the motor PWM and moves between the 4 states
void updateState(bool buttonJustPressed, int potValue) {
  switch (currentState) {

    case STATE_MANUAL_OFF:
      analogWrite(MOTOR_PIN, 0);
      if (buttonJustPressed) {
        currentState = STATE_MANUAL_ON;
      }
      break;

    case STATE_MANUAL_ON:
      // only follow the knob if it moved more than 12 counts, otherwise the speed flickers
      if (abs(potValue - lockedPotBaseline) > 12) {
        currentSpeed = map(potValue, 0, 1023, 0, 255);
        lockedPotBaseline = potValue;
      }
      analogWrite(MOTOR_PIN, currentSpeed);
      if (buttonJustPressed) {
        currentState = STATE_MANUAL_OFF;
      }
      break;

    case STATE_WEB_OVERRIDE:
      analogWrite(MOTOR_PIN, currentSpeed);

      if (millis() - lastHeartbeatTime > 2000) {
        currentState = STATE_FAULT_LOCKOUT; // no packet for 2 s
        stopPending = true;                 // report the stop time below
      }
      else if (buttonJustPressed) {
        currentState = STATE_MANUAL_OFF;
      }
      // turning the knob takes control back, 75 counts so motor noise can't do it
      else if (abs(potValue - lockedPotBaseline) > 75) {
        lockedPotBaseline = potValue;
        currentState = STATE_MANUAL_ON;
      }
      break;

    case STATE_FAULT_LOCKOUT:
      analogWrite(MOTOR_PIN, 0);
      if (stopPending) {                    // first pass after the trip: PWM is now 0
        Serial.print("#STOP,");
        Serial.println(millis() - lastHeartbeatTime);
        stopPending = false;
      }
      if (buttonJustPressed) {
        currentState = STATE_MANUAL_OFF;
      }
      break;
  }
}

// telemetry every 200 ms: <state,speed,pot>
void sendTelemetry(int potValue) {
  if (millis() - lastTelemetryTime >= 200) {
    lastTelemetryTime = millis();
    Serial.print("<");
    Serial.print((int)currentState);
    Serial.print(",");
    Serial.print(currentSpeed);
    Serial.print(",");
    Serial.print(potValue);
    Serial.println(">");
  }
}

void loop() {
  bool buttonJustPressed = checkButton();
  int potValue = readSmoothedPot();   // knob
  readSerial(potValue);
  updateState(buttonJustPressed, potValue);
  sendTelemetry(potValue);
}
