"""Wiring schematic for the motor testbed (firmware/motor_fsm).

Edit this file, then regenerate the images:
    pip install schemdraw
    python docs/diagrams/schematic.py
Writes docs/diagrams/schematic.svg (and .png if cairosvg is installed).
"""
import os

import schemdraw
import schemdraw.elements as elm

HERE = os.path.dirname(os.path.abspath(__file__))
SVG = os.path.join(HERE, "schematic.svg")

schemdraw.config(fontsize=12, font="sans-serif", lw=1.6)

with schemdraw.Drawing(file=SVG, show=False) as d:
    d.config(unit=2.5, margin=1.2)

    # U1: Arduino Uno R3 (only the pins this circuit uses)
    U1 = d.add(elm.Ic(
        pins=[
            elm.IcPin(name="D9", pin="PWM", side="right", slot="3/3"),
            elm.IcPin(name="A0", side="right", slot="2/3"),
            elm.IcPin(name="D2", side="right", slot="1/3"),
            elm.IcPin(name="5V", side="top"),
            elm.IcPin(name="GND", side="bottom"),
            elm.IcPin(name="USB", side="left", slot="1/3"),
        ],
        size=(3.2, 8.4), pinspacing=2.6, edgepadH=0.5,
    ))
    d.add(elm.Label().at((U1.absanchors['D2'][0] - 2.9, (U1.absanchors['D9'][1] + U1.absanchors['A0'][1]) / 2 + 0.6))
          .label("U1\nArduino\nUno R3", halign="left", valign="top"))
    d.add(elm.Line().up(0.6).at(U1.absanchors['5V']))
    d.add(elm.Vdd().label("+5V"))
    d.add(elm.Line().down(0.6).at(U1.absanchors['GND']))
    d.add(elm.Ground())
    d.add(elm.Line().left(1.6).at(U1.absanchors['USB']).label("J1 USB", loc="top"))
    d.add(elm.Label().label("to Pi 5", loc="left", halign="right"))

    # SW1: push button, D2 to GND (INPUT_PULLUP, active low)
    d.add(elm.Line().right(1.2).at(U1.absanchors['D2']))
    d.add(elm.Button().down().label("SW1", loc="bottom", ofst=0.25))
    d.add(elm.Ground())

    # R2: 10k pot, wiper to A0
    d.add(elm.Line().right(3.6).at(U1.absanchors['A0']))
    d.add(elm.Line().right(0.4))
    R2 = d.add(elm.Potentiometer().up().anchor("tap").label(["R2", "10k"], loc="bottom", ofst=0.25).flip())
    d.add(elm.Line().up(0.3).at(R2.end))
    d.add(elm.Vdd().label("+5V"))
    d.add(elm.Line().down(0.3).at(R2.start))
    d.add(elm.Ground())

    # R1 + Q1: low-side switch for the motor
    d.add(elm.Line().right(6.0).at(U1.absanchors['D9']))
    d.add(elm.Resistor().right().label(["R1", "330"], loc="top"))
    Q1 = d.add(elm.BjtNpn(circle=True).anchor("base").label("Q1\nS8050", loc="right", ofst=(0.6, 0)))
    d.add(elm.Label().at((Q1.base[0] - 0.25, Q1.base[1] + 0.28)).label("B", fontsize=10))
    d.add(elm.Label().at((Q1.collector[0] + 0.3, Q1.collector[1] + 0.05)).label("C", fontsize=10))
    d.add(elm.Label().at((Q1.emitter[0] + 0.3, Q1.emitter[1] - 0.05)).label("E", fontsize=10))
    d.add(elm.Line().down(0.4).at(Q1.emitter))
    d.add(elm.Ground())

    # M1 with D1 flyback across it (cathode to +5V)
    d.add(elm.Line().up(0.5).at(Q1.collector))
    node = d.add(elm.Dot())
    M1 = d.add(elm.Motor().up().label(["M1", "DC motor"], loc="top", ofst=0.25).flip())
    top = d.add(elm.Dot())
    d.add(elm.Line().up(0.4))
    d.add(elm.Vdd().label("+5V"))
    d.add(elm.Line().right(1.8).at(node.center))
    d.add(elm.Diode().up().toy(top.center).label(["D1", "1N4007"], loc="bottom", ofst=0.25))
    d.add(elm.Line().left(1.8).tox(top.center))

    # C1: bulk decoupling on the 5 V rail
    d.add(elm.Vdd().at((Q1.collector[0] + 4.6, Q1.collector[1] + 3.6)).label("+5V"))
    d.add(elm.Capacitor(polar=True).down().at((Q1.collector[0] + 4.6, Q1.collector[1] + 3.6))
          .label(["C1", "10µF"], loc="bottom", ofst=0.25))
    d.add(elm.Ground())

    # Notes and title block (bottom of the sheet)
    nx, ny = U1.absanchors['GND'][0] - 2.4, U1.absanchors['GND'][1] - 2.4
    notes = ("NOTES\n"
             "1. +5V = U1 5V pin. U1 is powered over USB by the Pi 5,\n"
             "    which also carries serial (/dev/ttyACM0, 9600 baud).\n"
             "2. Base current = (5 - 0.7 V) / 330 = 13 mA, under the 20 mA pin limit.\n"
             "3. D2 uses INPUT_PULLUP: SW1 is active low.\n"
             "4. Known limitation: M1 shares the logic 5V rail. Fine for a small\n"
             "    hobby motor; use a separate supply (common GND) for larger.\n"
             "5. S8050 pinout differs by vendor; check E-B-C before wiring.")
    d.add(elm.Label().at((nx, ny)).label(notes, halign="left", valign="top", fontsize=10.5))

    bx, by = nx + 15.2, ny + 0.2
    w, h = 9.6, 3.0
    d.add(elm.Line().at((bx, by)).to((bx + w, by)))
    d.add(elm.Line().at((bx + w, by)).to((bx + w, by - h)))
    d.add(elm.Line().at((bx + w, by - h)).to((bx, by - h)))
    d.add(elm.Line().at((bx, by - h)).to((bx, by)))
    d.add(elm.Line().at((bx, by - 1.2)).to((bx + w, by - 1.2)))
    d.add(elm.Line().at((bx, by - 2.1)).to((bx + w, by - 2.1)))
    d.add(elm.Line().at((bx + 4.8, by - 2.1)).to((bx + 4.8, by - h)))
    d.add(elm.Label().at((bx + 0.25, by - 0.35)).label(
        "Motor control testbed: motor driver and inputs", halign="left", valign="top", fontsize=11.5))
    d.add(elm.Label().at((bx + 0.25, by - 0.8)).label(
        "github.com/Norbu-Khangsampa/arduno_project1", halign="left", valign="top", fontsize=9.5))
    d.add(elm.Label().at((bx + 0.25, by - 1.45)).label(
        "Drawn by: Tenzin Norbu Gurung", halign="left", valign="top", fontsize=10))
    d.add(elm.Label().at((bx + 0.25, by - 2.35)).label("Rev A   2026-12-03", halign="left", valign="top", fontsize=10))
    d.add(elm.Label().at((bx + 5.05, by - 2.35)).label("Sheet 1 of 1", halign="left", valign="top", fontsize=10))

print("wrote", SVG)
try:
    import cairosvg
    cairosvg.svg2png(url=SVG, write_to=SVG[:-4] + ".png", scale=2.0, background_color="white")
    print("wrote", SVG[:-4] + ".png")
except ImportError:
    pass
