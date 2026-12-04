"""Pi GPIO check: the LED on GPIO 22 lights while the button on GPIO 17 is held."""

from gpiozero import LED, Button
from signal import pause

led = LED(22)  # same wiring as src/iot_node.py
button = Button(17)

def button_pressed():
    print("button pressed, LED on")
    led.on()

def button_released():
    print("button released, LED off")
    led.off()

button.when_pressed = button_pressed
button.when_released = button_released

print("Press the button on GPIO 17 (Ctrl+C to quit)")
pause()
