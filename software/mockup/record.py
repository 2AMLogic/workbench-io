#!/usr/bin/env python3
"""Record the transactions the mockup replays, from the simulated board with the emulator's real design inside.

  python3 record.py <emulator clone>     builds the RTL simulator and writes recordings.js
"""
import json, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIRMWARE = HERE.parents[1] / "firmware"
sys.path.insert(0, str(FIRMWARE / "test"))
import test_targets

REQUESTS = [   # name, bus, target, volts, what the user typed, host_txn.py arguments, arguments for decoding, expected status
    ("Read four bytes", "i2c", "i2c", 3.3, {"address": "0x50", "write": "0x20", "read": 4}, ["--address", "0x50", "--write", "0x20", "--read", "4"], ["--read", "4"], 0x00),
    ("Write two bytes", "i2c", "i2c", 3.3, {"address": "0x50", "write": "0x20 0xA5 0x3C", "read": 0}, ["--address", "0x50", "--write", "0x20", "0xA5", "0x3C", "--read", "0"], ["--read", "0"], 0x00),
    ("Nobody at this address", "i2c", "i2c", 3.3, {"address": "0x51", "write": "0x20", "read": 1}, ["--address", "0x51", "--write", "0x20", "--read", "1"], ["--read", "1"], 0x01),
    ("Read a word", "swd", "swd-lenient", 3.3, {"op": "read", "address": "0x20000004"}, ["read", "--address", "0x20000004"], ["--op", "read"], 0x00),
    ("Write a word", "swd", "swd-lenient", 3.3, {"op": "write", "address": "0x20000008", "value": "0x12345678"}, ["write", "--address", "0x20000008", "--value", "0x12345678"], ["--op", "write"], 0x00),
    ("Address the chip refuses", "swd", "swd-lenient", 3.3, {"op": "read", "address": "0x30000000"}, ["read", "--address", "0x30000000"], ["--op", "read"], 0x11),
]


class Recorder(test_targets.TargetTest):
    def runTest(self):
        pass


def record(emulator, simulator):
    out = []
    for name, bus, target, volts, form, args, shape, status in REQUESTS:
        r = Recorder()
        r.emulator = emulator
        r.simulator = simulator
        with tempfile.TemporaryDirectory() as t:
            trace = Path(t) / "trace"
            r.setUp()
            try:
                r.control(f"vt {volts}")
                r.attach(target)
                if r.control(f"trace {trace}") != "1":
                    sys.exit(f"the simulated board cannot write {trace}")
                got = r.run_program(bus, *args)
                code, text = r.decode(bus, got, *shape)
            finally:
                r.tearDown()
            lines = [line.split() for line in trace.read_text().splitlines()]
        # The page explains a failure from the request alone, so only record the outcome each request is there to show.
        # host_txn.py exits 0 for success and 1 for a failure the chip reported.
        if got[-2:] != bytes([2, status]) or code != (status != 0) or f"status 0x{status:02X}" not in text:
            sys.exit(f"{name}: expected status 0x{status:02X}, the board returned {got.hex(' ')} "
                     f"and the decoder exited {code}: {text.strip()}")
        wires = [[int(v) for v in (c, *x)] for c, k, *x in lines if k == "w"]
        results = [[int(c), int(x[0])] for c, k, *x in lines if k == "r"]
        if bytes(b for _, b in results) != got:
            sys.exit("the trace and the board disagree")
        end = max(wires[-1][0], results[-1][0]) + 40
        out.append(dict(name=name, bus=bus, form=form, wires=wires, results=results, end=end, ok=status == 0))
        print(name, len(wires), "changes,", end, "cycles,", got.hex(" ")[:40], "|", text.strip()[:150])
    return out


def main():
    emulator = Path(sys.argv[1]).resolve()
    commit = subprocess.check_output(
        ["git", "-C", emulator, "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"],
        text=True,
    ).strip()
    build_root = FIRMWARE / "build"
    build_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="record-", dir=build_root) as tmp:
        build = Path(tmp)
        # Give Make relative, space-free paths to the new build and the selected checkout.
        (build / "emulator").symlink_to(emulator, target_is_directory=True)
        rel = build.relative_to(FIRMWARE)
        subprocess.run(
            ["make", f"B={rel}", f"EMULATOR={rel}/emulator", f"{rel}/rtl.stamp"],
            cwd=FIRMWARE, check=True,
        )
        out = record(emulator, build / "sim_board_rtl")

    with (HERE / "recordings.js").open("w") as f:
        f.write("// Written by record.py. Each wire entry is [clock cycle, clock wire, data wire, who drives data: 0 pull-up, 1 emulator, 2 target].\n")
        f.write(f"const RECORDED_WITH = {json.dumps(commit)};\nconst RECORDINGS = [\n")
        f.write(",\n".join(json.dumps(x, separators=(",", ":")) for x in out) + "\n];\n")


if __name__ == "__main__":
    main()
