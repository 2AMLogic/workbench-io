"""Regression for switching RTL checkouts. Pass a clean emulator clone at the revision in recordings.js."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

MOCKUP = Path(__file__).resolve().parent


def main(emulator):
    # Verilator requires a build path without spaces, even if TMPDIR (used for traces) has them.
    source_firmware = MOCKUP.parents[1] / "firmware"
    build_root = source_firmware / "build"
    build_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build_root) as tmp:
        root = Path(tmp)
        # Run the documented tools in a disposable workbench, including its default simulator cache.
        firmware = root / "firmware"
        shutil.copytree(source_firmware, firmware, ignore=shutil.ignore_patterns("build", "__pycache__"))
        mockup = root / "software/mockup"
        mockup.mkdir(parents=True)
        shutil.copy(MOCKUP / "record.py", mockup)

        for name in ("rtl", "src"):
            shutil.copytree(emulator / name, root / "slower" / name)
        core = root / "slower/rtl/protocol_core.v"
        source = core.read_text()
        if "wait_cnt <= imm8;" not in source:
            raise ValueError("Expected the WAIT implementation from the recorded emulator revision")
        core.write_text(source.replace("wait_cnt <= imm8;", "wait_cnt <= imm8 + 1'b1;"))
        subprocess.run(["make", "build/rtl.stamp", "EMULATOR=../slower"], cwd=firmware, check=True)

        # Reusing that simulator would label the slower trace with the clean revision.
        subprocess.run([sys.executable, "-O", mockup / "record.py", emulator], cwd=root, check=True)
        if (mockup / "recordings.js").read_bytes() != (MOCKUP / "recordings.js").read_bytes():
            raise AssertionError("Recording from the clean checkout did not reproduce recordings.js")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
