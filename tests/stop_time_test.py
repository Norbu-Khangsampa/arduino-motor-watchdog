"""Stop-time test for firmware/motor_fsm.

Measures how long the Arduino takes to cut motor PWM after the heartbeat
from the Pi stops, and checks that the fault lockout holds until the physical
button is pressed.

Each trial:
  1. Put the Uno in web override (<1,SPEED>) and send <H> heartbeats every
     200 ms for 3 s, like the dashboard does.
  2. Stop sending. Wait for the firmware's "#STOP,<ms>" line, which it prints
     the moment it sets PWM to 0 after the 2000 ms watchdog trips.
  3. Try to restart the motor from the "web" (<1,SPEED>). The firmware must
     ignore it and stay in state 3 (fault lockout) for the whole 1 s check.
     Do not press the button until the script asks: a press during the check
     is recorded as "not counted", not as a pass.
  4. Ask you to press the physical button, and wait for state 0 (off).

Two times are recorded per trial:
  fw_ms   - measured by the Arduino: last packet received -> PWM set to 0
  host_ms - measured on the Pi: last heartbeat written -> #STOP line read
            (includes the time on the serial line and this script's 50 ms
            read timeout, so it comes out about 48 ms longer)

Stop serial_bridge.py first: only one program can talk to the Uno.

Usage (on the Pi):
    python3 tests/stop_time_test.py
    python3 tests/stop_time_test.py --trials 20 --speed 150
"""

import argparse
import csv
import datetime
import os
import queue
import statistics
import subprocess
import sys
import threading
import time

import serial

HEARTBEAT_PERIOD_S = 0.2   # same rate as mqtt_dashboard.py
RUN_BEFORE_DROP_S = 3.0    # time in web override before the heartbeat stops
STOP_WAIT_S = 6.0          # give up on a trial if no #STOP within this
BUTTON_WAIT_S = 120.0      # how long to wait for the button press
CHECK_WINDOW_S = 1.0       # lockout check after the web restart (5 telemetry frames)


class Uno:
    """Serial link to the Uno with a background reader that timestamps lines."""

    def __init__(self, port, baud=9600):
        self.ser = serial.Serial(port, baud, timeout=0.05)
        time.sleep(2.5)                      # opening the port resets the Uno
        self.ser.reset_input_buffer()
        self.lines = queue.Queue()
        self.state = None                    # last telemetry state seen
        self._stop = False
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = b""
        while not self._stop:
            chunk = self.ser.read(64)
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                t = time.monotonic()
                line = raw.decode("utf-8", errors="ignore").strip()
                if line.startswith("<") and line.endswith(">"):
                    parts = line[1:-1].split(",")
                    if parts and parts[0].isdigit():
                        self.state = int(parts[0])
                self.lines.put((t, line))

    def send(self, packet):
        self.ser.write((packet + "\n").encode())
        self.ser.flush()
        return time.monotonic()

    def wait_state(self, want, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.state == want:
                return True
            time.sleep(0.05)
        return False

    def drain(self):
        while not self.lines.empty():
            self.lines.get_nowait()

    def close(self):
        self._stop = True
        time.sleep(0.1)
        self.ser.close()


def bridge_running():
    try:
        out = subprocess.run(["pgrep", "-f", "serial_bridge.py"],
                             capture_output=True, text=True)
        return out.returncode == 0
    except FileNotFoundError:
        return False


def run_trial(uno, n, speed, prompt):
    # Start from off.
    if uno.state != 0:
        prompt(f"[trial {n}] Uno is in state {uno.state}, not 0 (off). "
               "Press the physical button until the motor is off.")
        if not uno.wait_state(0, BUTTON_WAIT_S):
            raise RuntimeError("Uno never reached state 0 (off).")

    # 1. Web override with heartbeats.
    uno.send(f"<1,{speed}>")
    t_last = None
    end = time.monotonic() + RUN_BEFORE_DROP_S
    while time.monotonic() < end:
        time.sleep(HEARTBEAT_PERIOD_S)
        t_last = uno.send("<H>")
    if uno.state != 2:
        raise RuntimeError(f"Expected state 2 (web override), saw {uno.state}.")
    uno.drain()

    # 2. Heartbeat stopped. Wait for #STOP.
    fw_ms = host_ms = None
    end = t_last + STOP_WAIT_S
    while time.monotonic() < end:
        try:
            t, line = uno.lines.get(timeout=0.1)
        except queue.Empty:
            continue
        if line.startswith("#STOP,"):
            fw_ms = int(line.split(",")[1])
            host_ms = round((t - t_last) * 1000.0, 1)
            break
    if fw_ms is None:
        raise RuntimeError("No #STOP line. Is the instrumented firmware flashed?")
    prompt(f"  Motor stopped after {fw_ms} ms. Hands off the button: checking the lockout...")

    # 3. Lockout must ignore a web restart. Record every state seen in the
    #    window, so a failure can be told apart from an early button press:
    #    state 2 = web restart accepted (real failure), state 0 = button pressed.
    if not uno.wait_state(3, 1.0):
        raise RuntimeError(f"Expected state 3 (lockout), saw {uno.state}.")
    uno.send(f"<1,{speed}>")
    seen = []
    end = time.monotonic() + CHECK_WINDOW_S
    while time.monotonic() < end:
        if uno.state is not None and (not seen or seen[-1] != uno.state):
            seen.append(uno.state)
        time.sleep(0.02)
    lockout_held = seen == [3]
    if 2 in seen:
        prompt("  SAFETY FAILURE: the Uno accepted a web restart during lockout (state 2).")
    elif not lockout_held:
        prompt(f"  Not counted: states seen {seen}. The button was pressed during the "
               "check, so this trial says nothing about the lockout.")

    # 4. Physical reset.
    prompt(f"[trial {n}] Check done. Now press the physical button to clear the lockout.")
    if not uno.wait_state(0, BUTTON_WAIT_S):
        raise RuntimeError("Button press not seen (state never returned to 0).")
    return fw_ms, host_ms, lockout_held, "-".join(map(str, seen))


def summary(name, values):
    if len(values) < 2:
        return f"{name}: {values}"
    return (f"{name}: mean {statistics.mean(values):.1f} ms, "
            f"std {statistics.stdev(values):.1f} ms, "
            f"min {min(values)} ms, max {max(values)} ms (n={len(values)})")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", default=os.environ.get("SERIAL_PORT", "/dev/ttyACM0"))
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--speed", type=int, default=150, help="PWM 0-255 during the trial")
    ap.add_argument("--out", default=None, help="CSV path (default results/stop_time_<date>.csv)")
    ap.add_argument("--skip-bridge-check", action="store_true")
    args = ap.parse_args()

    if not args.skip_bridge_check and bridge_running():
        sys.exit("serial_bridge.py is running. Stop it first (Ctrl+C in its terminal), "
                 "then run this test again.")

    here = os.path.dirname(os.path.abspath(__file__))
    out = args.out or os.path.join(
        here, "..", "results",
        f"stop_time_{datetime.datetime.now():%Y-%m-%d_%H%M}.csv")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)

    print(f"Opening {args.port} (the Uno will reset)...")
    uno = Uno(args.port)
    if not uno.wait_state(0, 3.0):
        print(f"Note: first telemetry state is {uno.state}.")

    rows = []
    try:
        for n in range(1, args.trials + 1):
            print(f"\nTrial {n}/{args.trials}: motor on at PWM {args.speed}, "
                  f"heartbeat for {RUN_BEFORE_DROP_S:.0f} s, then the heartbeat stops...")
            fw_ms, host_ms, held, seen = run_trial(uno, n, args.speed, print)
            rows.append({"trial": n, "fw_ms": fw_ms, "host_ms": host_ms,
                         "lockout_held": held, "states_seen": seen, "pwm": args.speed})
            print(f"  fw {fw_ms} ms | host {host_ms} ms | lockout held: {held} (states {seen})")
    except KeyboardInterrupt:
        print("\nStopped early.")
    except RuntimeError as e:
        print(f"\nTrial failed: {e}")
    finally:
        uno.close()

    if not rows:
        sys.exit("No completed trials, nothing saved.")

    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    fw = [r["fw_ms"] for r in rows]
    host = [r["host_ms"] for r in rows]
    held = sum(r["lockout_held"] for r in rows)
    breached = sum("2" in r["states_seen"].split("-") for r in rows)
    early = len(rows) - held - breached
    print("\n=== Stop-time result ===")
    print(summary("Firmware (last packet -> PWM 0)", fw))
    print(summary("Host     (last heartbeat -> #STOP read)", host))
    print(f"Lockout held against a web restart: {held}/{len(rows)} trials")
    print(f"  web restart accepted (real failures): {breached}")
    print(f"  not counted, button pressed during the check: {early}")
    print(f"Saved {len(rows)} trials to {os.path.abspath(out)}")


if __name__ == "__main__":
    main()
