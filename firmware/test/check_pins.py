#!/usr/bin/env python3
"""Compare core/pins.h and lights/pins.h with the pins in hardware/generate_schematics.py."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../hardware"))
from check_pinouts import STM32
from generate_schematics import CTRL, LIGHT_PINS


def compare(what, code, board):
    wrong = sorted(k for k in code.keys() | board.keys() if code.get(k) != board.get(k))
    print(f"{len(board)} {what} pins, " + (f"different: {wrong}" if wrong else "all match the schematic"))
    return bool(wrong)


read = lambda name: open(os.path.join(HERE, "..", name)).read()
code = {name: int(num) for name, num in re.findall(r"PIN_(\w+) = (\d+)", read("core/pins.h")) if name != "COUNT"}
bad = compare("controller", code, {net: gpio for gpio, net in CTRL.items() if net})
code = {net: f"P{port}{pin}" for net, port, pin in re.findall(r"X\((\w+), (\w), (\d+)\)", read("lights/pins.h"))}
bad |= compare("light microcontroller", code, {net: STM32[int(p) - 1] for p, net in LIGHT_PINS.items() if net not in ("+3V3", "GND")})
lines = [int(pin) for pin in re.findall(r"X\(\w+(?:_SENSE|_MON|_RX), \w, (\d+)\)", read("lights/pins.h"))]
if sorted(lines) != list(range(16)):
    print("two watched lines share an EXTI number")
    bad = True
sys.exit(bad)
