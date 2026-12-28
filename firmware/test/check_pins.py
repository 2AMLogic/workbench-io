#!/usr/bin/env python3
"""Compare core/pins.h with the controller pins in hardware/generate_schematics.py."""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../hardware"))
from generate_schematics import CTRL

code = {name: int(num) for name, num in re.findall(r"PIN_(\w+) = (\d+)", open(os.path.join(HERE, "../core/pins.h")).read()) if name != "COUNT"}
board = {net: gpio for gpio, net in CTRL.items() if net}
wrong = sorted(k for k in code.keys() | board.keys() if code.get(k) != board.get(k))
print(f"{len(board)} controller pins, " + (f"different: {wrong}" if wrong else "all match the schematic"))
sys.exit(bool(wrong))
