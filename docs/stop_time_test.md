# Stop-time test

## What I wanted to check

When the motor is under web control, `firmware/motor_fsm` expects a packet from
the Pi at least every 2000 ms. If nothing arrives for longer than that, it goes
into lockout: PWM goes to 0 and it ignores web commands until the button on the
breadboard is pressed. I wanted to check two things:

1. how long after the last packet the PWM actually goes to 0
2. that a web "motor on" command sent during lockout really is ignored

## How it works

I added a few lines to the firmware for this. The first time it sets PWM to 0
after the watchdog trips, it prints `#STOP,<ms>`, where `<ms>` is `millis()`
at that moment minus the time the last packet came in. So the number comes
from the Uno's own clock and has no USB delay in it. `serial_bridge.py` ignores
the line because it doesn't have the `< >` framing.

`tests/stop_time_test.py` runs on the Pi and talks to the Uno directly. Each
trial:

1. sends `<1,150>` (motor on, web control) and then `<H>` every 200 ms for 3 s,
   same rate as the dashboard
2. stops sending and waits for the `#STOP` line
3. sends `<1,150>` again and checks the Uno stays in state 3 for 1 s
4. tells you to press the button, then waits for state 0

During step 3 it saves every state it sees. State 3 the whole time is a pass,
state 2 means the web restart got through (a real failure), and state 0 means
someone pressed the button too early, so the trial isn't counted. Don't press
the button until the script says so.

Each row of the CSV is one trial:

| Column | Meaning |
|---|---|
| `fw_ms` | Uno clock: last packet received to PWM set to 0. This is the result I use. |
| `host_ms` | Pi clock: last `<H>` written to `#STOP` line read. About 48 ms longer, see below. |
| `lockout_held` | `True` if the Uno stayed in state 3 for the whole 1 s check |
| `states_seen` | every state seen during the check, e.g. `3` or `3-0` |
| `pwm` | speed used for the trial |

This doesn't measure how long the motor takes to spin down. PWM at 0 means the
transistor is off, and then the motor coasts for a bit. That part isn't in
`fw_ms`. Slow-motion video would be one way to measure it.

## How to run it

On the Pi:

```bash
cd ~/arduino-motor-watchdog

# 1. stop serial_bridge.py if it's running (Ctrl+C), only one program can use the port

# 2. flash the firmware
arduino-cli compile --fqbn arduino:avr:uno firmware/motor_fsm
arduino-cli upload  --fqbn arduino:avr:uno -p /dev/ttyACM0 firmware/motor_fsm

# 3. run 20 trials, you press the button once per trial
python3 tests/stop_time_test.py --trials 20
```

The CSV goes into `results/` with the date and time in the name.

## Results (3 Dec 2026)

Elegoo Uno R3 on the Pi 5's USB, motor on the Uno 5 V pin, PWM 150, 20 trials.
Data: [`results/stop_time_2026-12-03_2059.csv`](../results/stop_time_2026-12-03_2059.csv)

| | Result |
|---|---|
| `fw_ms` | 2002 ms in 19 trials, 2003 ms in 1 |
| `host_ms` | 2048.6 to 2053.6 ms (mean 2050.2) |
| Lockout held against a web restart | 20 / 20 |

So PWM went to 0 2 to 3 ms after the 2000 ms limit every time.

### Why 2002 and not 2000

The check in the firmware is `millis() - lastHeartbeatTime > 2000`, so it trips
at 2001 ms. PWM is set to 0 on the next pass of `loop()`. One pass is about 1 ms
(mostly the 8 `analogRead()` calls for the knob, about 0.11 ms each), so
that's where the extra 2 ms comes from. `millis()` only counts whole
milliseconds, so 2002 and 2003 are basically the same result.

`host_ms` is about 48 ms longer, and most of that is on the Pi side and in my
script, not the firmware. At 9600 baud the `<H>` packet takes about 3 ms to get
to the Uno and the `#STOP,2002` line takes about 12.5 ms to come back. On top
of that the script only timestamps a line when `ser.read(64)` returns, and with
the 50 ms timeout I set that can be up to 50 ms after the bytes actually
arrived. I didn't separate those parts, so I use `fw_ms` as the result.

### First run

The first run is in `results/stop_time_2026-12-03_2050.csv`. The timing was the
same (2002 ms, two at 2003), but it only showed the lockout holding in 11 of 20
trials. That was me: I pressed the button as soon as the motor stopped, before
the script had finished its lockout check, so the Uno was already back in
state 0 because of the button. That version of the script only saved True or
False, so an early button press looked the same as a real failure.

I changed the script to save every state it sees during the check and to tell
me when to press the button. The second run (the one above) held in 20 of 20
and never left state 3. I didn't change the firmware between the two runs.
