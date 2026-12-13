# Arduino Motor Control

I built this to learn how to control a motor from a web page without it
running away when the connection drops. An Arduino Uno drives a small DC motor
through a transistor, and I can control it with a button and a knob on the
breadboard or from a phone or laptop through a Raspberry Pi 5. If the Uno stops
hearing from the Pi for 2 seconds while the web is in control, it turns the
motor off and stays locked out until someone presses the button.

[![Bench setup: Uno, breadboard, DC motor and Raspberry Pi 5. Click to watch the demo.](docs/media/demo-thumb.jpg)](https://norbu-khangsampa.github.io/projects/motor-testbed.html)

Demo video: click the photo, it opens my portfolio page (a 30 s clip and the
1:34 version with narration). The full 1080p video is also in
[`docs/media/demo.mp4`](docs/media/demo.mp4).

Result: in 20 trials the Uno cut the motor PWM 2002 ms after the last packet
(2003 ms once), against a 2000 ms limit, and ignored a web restart during
lockout every time. Method and data: [docs/stop_time_test.md](docs/stop_time_test.md)

## How it works

![System diagram](docs/diagrams/system.svg)

(made with Graphviz, source in [docs/diagrams/system.dot](docs/diagrams/system.dot))

The dashboard runs in the browser and talks to a Flask app on the Pi. The Flask
app and the serial bridge pass messages through a Mosquitto MQTT broker, and
the bridge talks to the Uno over USB serial. While the web is in control, the Uno
watches for the heartbeat that every dashboard poll (every 200 ms) sends. It
times this itself, so the motor still stops if the browser, Flask, the broker
or the bridge dies.

The firmware is a state machine with 4 states: 0 off, 1 knob control, 2 web
control, 3 lockout. The watchdog is only armed in state 2. In knob mode the
motor keeps running if the Pi goes down, on purpose, since someone is at the
bench.

## Two versions

I built this in two steps, and both are still in the repo:

- `firmware/motor_serial` + `src/pi_motor_server.py`: first version. Flask talks
  to the Uno directly over serial, and the motor just stops about 2 s after the
  page closes. No lockout.
- `firmware/motor_fsm` + `src/serial_bridge.py` + `src/mqtt_dashboard.py`: what's
  in the video. I rewrote the firmware as a proper state machine because the
  if/else version kept growing, and moved the Pi side to MQTT. Added the lockout
  and the "simulate Wi-Fi drop" button to test it.

`src/iot_node.py` and `tools/gpio_button_test.py` are separate small tests I did
with an LED and a button on the Pi's own GPIO pins.

## Problems I ran into

- The knob and the web slider fought each other. Motor noise made the pot
  reading jump, so the firmware thought the knob moved and took control back
  from the web. I average 8 readings, the knob only takes back control after a
  turn of more than 75 counts (out of 1023), and in knob mode it ignores changes
  of 12 or less so the speed doesn't flicker.
- The motor stopped by itself when the dashboard tab was in the background.
  Browsers slow down timers in tabs you aren't looking at, so the heartbeat got
  too slow. In the direct-serial version I moved the heartbeat into a Web Worker,
  which keeps its timing. The MQTT dashboard doesn't have this fix yet (see
  below).
- My first stop-time run said the lockout only held 11/20 times. It turned out
  I was pressing the button too early, so I changed the test script to record
  every state and tell me when to press. Details are in the test doc.

## Known issues / TODO

- The MQTT dashboard sends its heartbeat from a normal `setInterval`, so if the
  phone locks or the tab goes to the background it can trip the lockout. Also
  the heartbeat rides on `GET /telemetry`, which isn't great.
- `/cmd` in `mqtt_dashboard.py` doesn't check its inputs (`pi_motor_server.py`
  does).
- `serial_bridge.py` hardcodes 9600 baud; it should read a `BAUD_RATE`
  environment variable like its other settings.
- In `motor_serial`, an empty packet `<>` reuses leftover bytes in the receive
  buffer, so after `<1,150>` it would set the speed again and arm web mode.
  Nothing sends `<>`, but the parser should clear the buffer.
- If a second tab is open it keeps sending heartbeats, so "simulate Wi-Fi drop"
  only works with one tab open.
- Measure the motor's running and stall current and check it against the S8050.
- Redraw the schematic in KiCad.
- Measure how long the motor takes to coast to a stop after PWM goes to 0.
- Next project step: closed-loop speed control with an encoder motor and a PI
  loop.

## Limitations

This is a comm-loss watchdog, not a safety system. It's a software timer in
`loop()`, not the AVR's hardware watchdog, so if the Uno's code hangs the
motor keeps whatever PWM it had. A shorted transistor would also leave the
motor on, and the button is not an emergency stop.

## Hardware

Elegoo Uno R3, Raspberry Pi 5, small DC motor, S8050 NPN transistor with a 330
ohm base resistor, 1N4007 flyback diode, 10 uF capacitor, 10k pot and a push
button. The motor runs off the Uno's 5 V pin. Pins, schematic, power notes and
the serial protocol are in [docs/wiring.md](docs/wiring.md).

## Running it

1. Flash `firmware/motor_fsm` (or `motor_serial`) to the Uno with the Arduino
   IDE, or on the Pi with arduino-cli:

   ```bash
   arduino-cli compile --fqbn arduino:avr:uno firmware/motor_fsm
   arduino-cli upload --fqbn arduino:avr:uno -p /dev/ttyACM0 firmware/motor_fsm
   ```

2. On the Pi:

   ```bash
   sudo apt install -y python3-flask python3-serial python3-paho-mqtt mosquitto python3-gpiozero python3-lgpio
   sudo usermod -aG dialout $USER   # serial port access, log out and back in after
   ```

3. MQTT version (`motor_fsm`):

   ```bash
   sudo systemctl enable --now mosquitto
   python3 src/serial_bridge.py &
   python3 src/mqtt_dashboard.py
   ```

   Direct-serial version (`motor_serial`): `python3 src/pi_motor_server.py`
   (add `--port COM5` to run it from a Windows PC).

4. Open `http://<pi-hostname>.local:5000` on a phone or laptop on the same
   network.

The serial port, broker and dashboard port can be changed with the
`SERIAL_PORT`, `MQTT_BROKER`, `MQTT_PORT`, `DASHBOARD_HOST` and `DASHBOARD_PORT`
environment variables. There's no login on the dashboards, so only run them on
your own network.

`tools/serial_monitor.py` prints whatever the Uno sends and can send it a test
packet, which is handy for checking the wiring before starting the bridge.

## License

MIT, see [LICENSE](LICENSE).

## References

- The button debounce follows the Arduino "Debounce" example
- S8050 and 1N4007 datasheets
- Flask, paho-mqtt and pyserial docs
