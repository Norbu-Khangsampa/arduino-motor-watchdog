# Stop-time test

## What is measured

**Stop time:** how long the Arduino takes to cut motor PWM after the heartbeat
from the Pi stops arriving.

The firmware (`firmware/motor_fsm`) arms a 2,000 ms watchdog while the motor is
under web control. If no packet arrives for 2,000 ms, it enters fault lockout,
sets PWM to 0 and refuses any web command until the physical button is pressed.
This test checks both halves of that promise:

1. **Timing:** PWM reaches 0 close to 2,000 ms after the last packet.
2. **Lockout:** a web "motor on" command sent during lockout is ignored.

## How it is measured

The firmware prints one extra line, `#STOP,<ms>`, the first time it sets PWM to 0
after the watchdog trips. `<ms>` is `millis()` at that moment minus the time the
last packet was received, so it is measured by the Arduino's own clock with no
USB delay in it. `serial_bridge.py` ignores this line because it has no `< >`
framing, so normal operation is unaffected.

`tests/stop_time_test.py` runs on the Pi and talks to the Uno directly over USB.
For each trial it:

1. sends `<1,150>` (motor on, web control) and a `<H>` heartbeat every 200 ms
   for 3 s, the same rate as the dashboard;
2. stops sending, and waits for `#STOP`;
3. sends `<1,150>` again and checks the Uno stays in state 3 (lockout);
4. asks you to press the button, and waits for state 0 (off).

During step 3 it records every state the Uno passes through, so each trial is
labelled as a pass (state 3 throughout), a real failure (state 2: the web
restart was accepted) or not counted (state 0: the button was pressed during
the check). **Do not press the button until the script asks.**

Two numbers are saved per trial:

| Column | Meaning |
|---|---|
| `fw_ms` | Arduino clock: last packet received to PWM set to 0. **This is the headline number.** |
| `host_ms` | Pi clock: last heartbeat written to `#STOP` line read. Includes USB and Python delays, so it is a few ms longer. |
| `lockout_held` | `True` if the Uno stayed in state 3 for the whole 1 s check after a web restart. |
| `states_seen` | Every state seen during that check, in order, for example `3` or `3-0`. |

### What this does not measure

PWM at 0 means the transistor is switched off. The motor then coasts to a
stop, which takes extra time depending on the motor and its load. That
coast-down is not in `fw_ms`. It can be measured separately with slow-motion
video.

## Expected result

From the firmware's structure, `fw_ms` should be just over 2,000 ms: the
watchdog trips on the first loop pass after 2,000 ms, and PWM is set to 0 on the
next pass. Each pass takes a few ms (8 ADC reads plus serial handling), so a
result of about 2,001 to 2,010 ms with a small spread is expected. Against a
simulated Uno the script measured 2,002 ms.

## How to run it

On the Pi, from the project folder:

```bash
cd ~/arduno_project1

# 1. Stop serial_bridge.py if it is running (Ctrl+C in its terminal).

# 2. Flash the instrumented firmware.
arduino-cli compile --fqbn arduino:avr:uno firmware/motor_fsm
arduino-cli upload  --fqbn arduino:avr:uno -p /dev/ttyACM0 firmware/motor_fsm

# 3. Run 20 trials. Keep a hand near the button: you press it once per trial.
python3 tests/stop_time_test.py --trials 20
```

Results are saved to `results/stop_time_<date>_<time>.csv`, and the script prints
the mean, standard deviation, minimum and maximum.

## Results

Run on 3 December 2026. Setup: Elegoo Uno R3 on Raspberry Pi 5 USB, motor
powered from the Uno 5 V pin, PWM 150. Data:
[`results/stop_time_2026-12-03_2059.csv`](../results/stop_time_2026-12-03_2059.csv).

| | Mean | Std | Min | Max | Trials |
|---|---|---|---|---|---|
| Firmware stop time (`fw_ms`) | **2,002.0 ms** | 0.2 ms | 2,002 ms | 2,003 ms | 20 |
| Host-observed (`host_ms`) | 2,050.2 ms | 1.1 ms | 2,048.6 ms | 2,053.6 ms | 20 |
| Lockout held against a web restart | | | | | **20/20** |

Std is the sample standard deviation over the 20 trials.

**Reading the numbers.** The firmware cuts PWM 2 to 3 ms after the 2,000 ms
watchdog limit, in every trial, which matches the expected one or two loop passes.
The host-observed time is about 48 ms longer and just as steady: that gap is the
Pi's USB serial stack delivering the `#STOP` line, not the firmware, so the
firmware number is the one that describes the safety behaviour.

### First run, and why the script changed

The first run (`results/stop_time_2026-12-03_2050.csv`) gave the same timing,
2,002.1 ± 0.3 ms, but recorded the lockout as held in only 11/20 trials. In that
run the button was pressed as soon as the motor stopped, which was before the
script's lockout check had finished, so the Uno had already been reset to off
(state 0) by the button. That version of the script only saved True or False, so
an early press and a real breach looked the same. The script was changed to
record every state seen during the check and to tell the operator when to press.
The second run, with the button pressed only when asked, held in 20/20 trials and
saw no state other than 3. No firmware change was made between the two runs.
