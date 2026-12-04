# Wiring

## Parts

| Part | Notes |
|------|-------|
| Elegoo Uno R3 | Plugged into the Pi by USB (`/dev/ttyACM0`) |
| Small DC motor | Runs off the Uno 5 V pin (see the power note below) |
| S8050 NPN transistor | Low-side switch for the motor, driven from D9 |
| 330 ohm resistor | Between D9 and the S8050 base |
| 1N4007 diode | Flyback diode across the motor |
| 10 uF capacitor | On the 5 V rail |
| 10k potentiometer | Speed knob |
| Push button | On/off, and clears the lockout |
| Raspberry Pi 5 | Runs the dashboards and the MQTT broker |

## Uno pins

| Uno pin | Goes to |
|-------------|-------------|
| D2 | Push button to GND (internal pull-up, so no resistor) |
| A0 | Pot wiper (middle leg), outer legs to 5 V and GND |
| D9 (PWM) | S8050 base through the 330 ohm resistor |
| 5 V | + rail: motor, diode stripe side, pot, capacitor |
| GND | - rail: S8050 emitter, pot, button, capacitor |
| USB | Pi 5 (power and serial at 9600 baud) |

![Wiring schematic](diagrams/schematic.svg)

I drew the schematic with schemdraw in Python:
[`diagrams/schematic.py`](diagrams/schematic.py). To regenerate it:
`pip install schemdraw`, then `python docs/diagrams/schematic.py`.

Base current is (5 - 0.7) / 330, about 13 mA, which is under the 20 mA
recommended for an Uno pin (40 mA is the absolute max). The S8050 pinout is different between vendors, so check which
leg is E, B and C on yours before wiring it.

## Power

The motor runs straight off the Uno's 5 V pin, which gets its power from the
Pi's USB port. That keeps it to one cable, but it means the motor's start-up
current comes out of the same 5 V rail as the microcontroller. A big enough dip
can reset the Uno. If the port drops, `serial_bridge.py` tries to reopen it. For a
bigger motor I would give it its own supply and connect that supply's ground
to the Uno GND.

I haven't measured the motor's running and stall current yet, so I don't know
how close it gets to the S8050's limit. That's on the TODO list.

## Pi 5 GPIO (only for iot_node.py and gpio_button_test.py)

| Part | GPIO | Header pin |
|-----------|------|------------|
| LED with 330 ohm resistor to GND | GPIO 22 | 15 |
| Push button to GND (internal pull-up) | GPIO 17 | 11 |

## Serial protocol

Every packet is wrapped in `<` and `>` and ends with a newline. Anything
without the brackets (like the `#STOP` line used by the stop-time test) gets
ignored by the bridge and the dashboards.

| Direction | Packet | Meaning |
|-----------|--------|---------|
| Pi to Uno | `<1,180>` | Motor on at PWM 180, web control |
| Pi to Uno | `<1>` / `<0>` | Motor on at the current speed / off |
| Pi to Uno | `<H>` | Heartbeat, has to arrive at least every 2 s in web mode |
| Pi to Uno | `<X>` | Server shutting down (motor_serial only) |
| Uno to Pi | `<state,speed,pot>` | Telemetry every 200 ms |

`motor_fsm` sends `state` as 0 = off, 1 = knob control, 2 = web control,
3 = lockout (press the button to clear it). `motor_serial` sends 0 or 1 for
motor off/on instead.
