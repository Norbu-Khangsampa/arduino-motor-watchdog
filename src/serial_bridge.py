"""USB serial <-> MQTT bridge for the motor FSM.

Forwards commands from the "motor/cmd" topic to the Arduino and publishes the
Arduino's <state,speed,pot> telemetry to "motor/telemetry". Pairs with
firmware/motor_fsm and src/mqtt_dashboard.py.

Settings come from environment variables:
    SERIAL_PORT  (default /dev/ttyACM0)
    MQTT_BROKER  (default localhost)
    MQTT_PORT    (default 1883)
"""

import os
import threading
import time

import paho.mqtt.client as mqtt
import serial

SERIAL_PORT = os.environ.get("SERIAL_PORT", "/dev/ttyACM0")
BAUD_RATE = 9600
MQTT_BROKER = os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))


def make_mqtt_client():
    """Create a client that works with both paho-mqtt 1.x and 2.x."""
    try:
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)
    except AttributeError:  # paho-mqtt < 2.0
        return mqtt.Client()

ser = None
serial_lock = threading.Lock()  # the MQTT thread and the main loop both use the port

def connect_arduino():
    """Open (or reopen) the serial port, retrying until the Uno shows up."""
    global ser
    while True:
        try:
            print(f"Connecting to {SERIAL_PORT}...")
            if ser is not None:
                try:
                    ser.close()
                except Exception:
                    pass
            new_ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.2)
            time.sleep(2.0)  # the Uno resets when the port opens
            new_ser.reset_input_buffer()
            ser = new_ser
            print("Arduino connected")
            return
        except Exception as e:
            print(f"{SERIAL_PORT} not available ({e}), retrying")
            time.sleep(1.0)

connect_arduino()

# commands from the dashboard arrive on motor/cmd
def on_message(client, userdata, msg):
    global ser
    command_str = msg.payload.decode('utf-8').strip()
    if command_str != "<H>":
        print(f"cmd -> Arduino: {command_str}")
    
    with serial_lock:
        if ser is not None:
            try:
                ser.write((command_str + "\n").encode('utf-8'))
                ser.flush()
            except OSError:
                # the main loop notices the error and reconnects
                pass

mqtt_client = make_mqtt_client()
mqtt_client.on_message = on_message
mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
mqtt_client.subscribe("motor/cmd")
mqtt_client.loop_start()

print("bridge running, publishing to motor/telemetry")

# main loop, reconnects if the port drops
try:
    while True:
        try:
            line = None
            with serial_lock:
                if ser is not None and ser.in_waiting > 0:
                    line = ser.readline().decode('utf-8', errors='ignore').strip()
            
            if line and line.startswith("<") and line.endswith(">"):
                mqtt_client.publish("motor/telemetry", line)

        except (OSError, serial.SerialException) as e:
            print(f"serial error ({e}), reconnecting")
            with serial_lock:
                connect_arduino()

        time.sleep(0.01)

except KeyboardInterrupt:
    print("\nstopping bridge")
    mqtt_client.loop_stop()
    if ser is not None:
        ser.close()