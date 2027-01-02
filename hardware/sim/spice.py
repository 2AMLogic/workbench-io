"""Run one transient deck and require every named measurement."""
import math
import re
import subprocess
import tempfile
from pathlib import Path


def run(deck, inspect=None):
    names = re.findall(r"^meas tran (\w+)", deck, re.M)
    if not names or len(set(names)) != len(names):
        raise ValueError("missing or duplicate measurement names")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        (path / "test.cir").write_text(deck)
        result = subprocess.run(["ngspice", "-b", "test.cir"], cwd=path, capture_output=True, text=True, timeout=30)
        values = {}
        for name in names:
            match = re.search(rf"^{name}\s*=\s*([-+.\deE]+)", result.stdout, re.M)
            if result.returncode or not match or not math.isfinite(float(match[1])):
                raise ValueError(f"missing {name}\n{result.stderr[-500:]}\n{result.stdout[-1500:]}")
            values[name] = float(match[1])
        if inspect:
            inspect(path)
        return values
