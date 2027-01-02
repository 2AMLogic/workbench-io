"""Exercise the coverage CLI against the pinned sources and deliberately broken copies."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from check_protocols import DOCS, TABLE


def run(*args, error=None):
    result = subprocess.run(
        [sys.executable, DOCS / "check_protocols.py", *args], capture_output=True, text=True, check=False
    )
    if error is None:
        if result.returncode:
            raise AssertionError(result.stderr)
        print(result.stdout.strip())
    else:
        if result.returncode != 1 or error not in result.stderr:
            raise AssertionError(f"expected exit 1 and {error!r}, got {result.returncode}: {result.stderr}")
        print(f"exit 1 as expected: {error}")


def check_copies(source, tmp):
    run("--emulator", source)
    text = (DOCS / "protocols.md").read_text(encoding="utf-8")
    copy = tmp / "coverage.md"
    for name in ("uart_rx_9600.asm", "eth_10bt_n.asm", "gpib"):
        rows = [line for line in text.splitlines() if not line.startswith(f"| `{name}` |")]
        copy.write_text("\n".join(rows), encoding="utf-8")
        run("--coverage", copy, error=f"missing coverage: {name}")
    copy.write_text(text.replace("12 →UO0–7 DIO", "11 →UO0–7 DIO"), encoding="utf-8")
    run("--coverage", copy, error="gpib: check line count")
    copy.write_text(text.replace("→UO0 TX | — | L | First", "→UO7 TX | — | L | First"), encoding="utf-8")
    run("--coverage", copy, error="uart_tx.asm: first-board claim")
    copy.write_text(text.replace("**333 ×**", "333"), encoding="utf-8")
    run("--coverage", copy, error="lin: expected **333 ×**")

    # Borrow the local objects read-only. Only the lists and word counts need a working copy.
    root = tmp / "emulator"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", source, root], check=True)
    subprocess.run(["git", "-C", root, "checkout", "HEAD", "--", "README.md", TABLE, "firmware/build"], check=True)
    run("--emulator", root)
    table = root / TABLE
    original = table.read_text(encoding="utf-8")
    table.write_text(original.replace("`gpib`", "`gpib_renamed`"), encoding="utf-8")
    run("--emulator", root, error="missing coverage: gpib_renamed")
    table.write_text(original, encoding="utf-8")
    for path in (root / "README.md", table):
        saved = path.rename(path.with_suffix(".saved"))
        run("--emulator", root, error=str(path))
        saved.rename(path)


def check_offline(tmp):
    """Break the port column in copies. No emulator checkout is needed."""
    text = (DOCS / "protocols.md").read_text(encoding="utf-8")
    copy = tmp / "coverage.md"
    run()
    copy.write_text(text.replace("| First · UART send | Header |", "| First · UART send |  |"), encoding="utf-8")
    run("--coverage", copy, error="uart_tx.asm: no port entry")
    copy.write_text(text.replace("| RJ45 |", "| RJ11 |"), encoding="utf-8")
    run("--coverage", copy, error="eth_10bt_p.asm: undefined port RJ11")
    for name in ("USB-C", "DC barrel"):  # inputs, defined outside the markers
        copy.write_text(text.replace("| First · UART send | Header |", f"| First · UART send | {name} |"), encoding="utf-8")
        run("--coverage", copy, error=f"uart_tx.asm: undefined port {name}")
    copy.write_text(text.replace("| First · UART send | Header |", "| First · UART send |"), encoding="utf-8")
    run("--coverage", copy, error="incomplete coverage: uart_tx.asm")
    copy.write_text(text.replace("[RS-232 card]", "[RS-233 card]"), encoding="utf-8")
    run("--coverage", copy, error="undefined card: RS-233 card")
    copy.write_text(text.replace("cards/rs232.md", "cards/can.md"), encoding="utf-8")
    run("--coverage", copy, error="RS-232 card: wrong design sheet")
    copy.write_text(text.replace("| CAN card |", "| MIDI card |"), encoding="utf-8")
    run("--coverage", copy, error="can_2a.asm: missing from MIDI card design")
    copy.write_text(text.replace("| CAN card |", "| Header |"), encoding="utf-8")
    run("--coverage", copy, error="can_2a.asm: listed on CAN card design but assigned to Header")
    copy.write_text(text.replace("| First · UART send | Header |", "| First · UART send | RS-232 card |"), encoding="utf-8")
    run("--coverage", copy, error="uart_tx.asm: keep Header as primary UART port")
    ports = (DOCS / "ports.md").read_text(encoding="utf-8")
    begin, end = "<!-- ports:begin -->", "<!-- ports:end -->"
    # Without an end marker, a name that is only in a later table must not count as a port.
    renamed = ports.replace("| `GPIB card` |", "| `GPIB gone` |", 1)
    swapped = ports.replace(begin, "@").replace(end, begin).replace("@", end)
    broken = tmp / "ports.md"
    for text in (ports.replace(begin, ""), renamed.replace(end, ""), swapped, ports + begin, ports + end):
        broken.write_text(text, encoding="utf-8")
        run("--ports", broken, error="ports.md: needs one ports:begin marker")
    broken.write_text(renamed, encoding="utf-8")
    run("--ports", broken, error="gpib: undefined port GPIB card")
    broken.write_text(ports.replace("| `RS-232 card` |", "| `Other card` |", 1), encoding="utf-8")
    run("--ports", broken, error="undefined card: RS-232 card")
    broken.write_text("<!-- ports:begin -->\n| Port | Board |\n|---|---|\n<!-- ports:end -->\n", encoding="utf-8")
    run("--ports", broken, error="ports.md: no ports between the markers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("emulator", type=Path, nargs="?", help="also check the source lists in this emulator checkout")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        check_offline(tmp)
        if args.emulator:
            check_copies(args.emulator.resolve(), tmp)
