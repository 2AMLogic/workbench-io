#!/usr/bin/env python3
"""Record the transactions the mockup replays, from the simulated board with the emulator's real design inside.

  make -C firmware build/rtl.stamp EMULATOR=<path>, then: record.py <emulator clone>     writes recordings.js
"""
import hashlib, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../../firmware/test"))
import test_targets

REQUESTS = [   # name, bus, target, volts, what the user typed, host_txn.py arguments, arguments for decoding
    ("Read four bytes", "i2c", "i2c", 3.3, {"address": "0x50", "write": "0x20", "read": 4}, ["--address", "0x50", "--write", "0x20", "--read", "4"], ["--read", "4"]),
    ("Write two bytes", "i2c", "i2c", 3.3, {"address": "0x50", "write": "0x20 0xA5 0x3C", "read": 0}, ["--address", "0x50", "--write", "0x20", "0xA5", "0x3C", "--read", "0"], ["--read", "0"]),
    ("Nobody at this address", "i2c", "i2c", 3.3, {"address": "0x51", "write": "0x20", "read": 1}, ["--address", "0x51", "--write", "0x20", "--read", "1"], ["--read", "1"]),
    ("Connect", "swd", "swd", 3.3, {"op": "connect"}, ["connect"], ["--op", "connect"]),
    ("Read a word", "swd", "swd", 3.3, {"op": "read", "address": "0x20000004"}, ["read", "--address", "0x20000004"], ["--op", "read"]),
    ("Write a word", "swd", "swd", 3.3, {"op": "write", "address": "0x20000008", "value": "0x12345678"}, ["write", "--address", "0x20000008", "--value", "0x12345678"], ["--op", "write"]),
    ("Address the chip refuses", "swd", "swd", 3.3, {"op": "read", "address": "0x30000000"}, ["read", "--address", "0x30000000"], ["--op", "read"]),
]


class Recorder(test_targets.TargetTest):
    def runTest(self):
        pass


def main():
    test_targets.EMULATOR = sys.argv[1]
    out = []
    for name, bus, target, volts, form, args, shape in REQUESTS:
        r = Recorder()
        r.setUp()
        with tempfile.TemporaryDirectory() as t:
            r.control(f"vt {volts}")
            r.attach(target)
            if bus == "swd" and args != ["connect"]:
                r.swd_connect()                       # not recorded: the trace starts after it
            if r.control(f"trace {t}/trace") != "1":
                sys.exit(f"the simulated board cannot write {t}/trace")
            got = r.run_program(bus, *args)
            code, text = r.decode(bus, got, *shape)
            r.tearDown()
            lines = [x.split() for x in open(f"{t}/trace")]
        wires = [[int(v) for v in (c, *x)] for c, k, *x in lines if k == "w"]
        results = [[int(c), int(x[0])] for c, k, *x in lines if k == "r"]
        if bytes(b for _, b in results) != got:
            sys.exit("the trace and the board disagree")
        end = max(wires[-1][0], results[-1][0]) + 40
        out.append(dict(name=name, bus=bus, form=form, wires=wires, results=results, end=end, ok=code == 0, decoded=text.strip()))
        print(name, len(wires), "changes,", end, "cycles,", got.hex(" ")[:40], "|", text.strip()[:150])
    tool = hashlib.sha256(open(os.path.join(sys.argv[1], "firmware/tools/host_txn.py"), "rb").read()).hexdigest()[:12]
    with open(os.path.join(HERE, "recordings.js"), "w") as f:
        f.write("// Written by record.py. Each wire entry is [clock cycle, clock wire, data wire, who drives data: 0 pull-up, 1 emulator, 2 target].\n")
        f.write(f"const RECORDED_WITH = {json.dumps('host_txn.py ' + tool)};\nconst RECORDINGS = [\n")
        f.write(",\n".join(json.dumps(x, separators=(",", ":")) for x in out) + "\n];\n")


if __name__ == "__main__":
    main()
