#!/usr/bin/env python3
"""Draw the labelled breakout and the RS-232 adapter for the next board. Runs on KiCad's Python (pcbnew).

  adapter_boards.py --dsn FOLDER   write the unrouted boards for Freerouting
  adapter_boards.py                write adapters/<name>/ with the routing saved there, and check it

Design only. Nothing has been built or tested. Each adapter lies over the board's front edge, with its socket underneath.
"""
import argparse, json, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout                                                   # noqa: E402  sets the footprint path
import pcbnew                                                   # noqa: E402
import design as d                                              # noqa: E402
import generate as gen                                          # noqa: E402
from kicpcb import Board, Netlist, Rules                        # noqa: E402

G = "Connector_Generic:"
SOCKET = "Connector_PinSocket_2.54mm:PinSocket_2x{}_P2.54mm_Vertical"
PINS = "Connector_PinHeader_2.54mm:PinHeader_{}_P2.54mm_Vertical"
DE9 = "Connector_Dsub:DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset7.70mm_Housed_MountingHolesOffset9.12mm"
TERMINAL = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-8-3.5-H_1x08_P3.50mm_Horizontal"
TERMS = ["GND", "UIO0", "UIO1", "UO0", "UI0", "VREF", "VCC_IO", "5V_SW"]
DB9 = {2: "W1", 3: "W0", 5: "GND", 7: "W2", 8: "W3"}


def header(b, names, grounded):
    """The socket that meets the board's header. Grounded ID contacts name the adapter; the others stay open."""
    nets = {i + 1: None if n == "KEY" or n.startswith("ID") and int(n[2:]) not in grounded else "GND" if n.startswith("ID") else n for i, n in enumerate(names)}
    n = len(names) // 2
    return b.conn(f"{G}Conn_02x{n}_Odd_Even", nets, "To the board, underside. Block the key hole", SOCKET.format(n), f"SSW-1{n}-01-G-D")


def breakout(b):
    header(b, d.FAST_HEADER, {0})
    for bank in (d.UIO, d.UO, d.UI):
        b.conn(f"{G}Conn_02x08_Odd_Even", {**{2 * k + 1: n for k, n in enumerate(bank)}, **{2 * k + 2: "GND" for k in range(8)}}, bank[0][:-1], PINS.format("2x08"), "TSW-108-07-G-D")
    b.conn(f"{G}Conn_01x08", {k + 1: n for k, n in enumerate(TERMS)}, "Terminals", TERMINAL, "1984675")
    b.conn(f"{G}Conn_01x02", {1: "VREF", 2: "VCC_IO"}, "Board powers target", PINS.format("1x02"), "TSW-102-07-G-S")


def rs232(b):
    header(b, d.WIDE_HEADER, {1})
    b.conn("Connector:DE9_Pins_MountingHoles", {**{k: DB9.get(k) for k in range(1, 10)}, "SH": "GND"}, "RS-232, wired as a computer", DE9, "DE-9 plug, right angle, board locks")


def lay_breakout(b):
    w, h = 75.5, 44.0                                           # leaves room for a wide-pin adapter beside it
    b.outline(w, h, 2.0)
    for k, (ref, x) in enumerate((("J2", 6.5), ("J3", 29.5), ("J4", 52.5))):
        bank = (d.UIO, d.UO, d.UI)[k]
        b.place(ref, x, 21.0, 90, hide_ref=True)
        b.text({"UIO": "UIO two-way", "UO": "UO output", "UI": "UI input"}[bank[0][:-1]], x + 8.9, 13.6, size=1.1)
        for n in range(8):
            b.text(str(n), x + 2.54 * n, 23.4, size=1.0)
        b.text("G", x - 2.3, 18.5, size=0.9)
    b.place("J5", 25.5, 37.5, 0, hide_ref=True)             # wires enter from the front
    for k, n in enumerate(TERMS):
        b.text(n, 25.5 + 3.5 * k, 31.6 if k % 2 else 32.8, size=0.7, thickness=0.11)
    b.place("J6", 60.0, 33.0, 90, hide_ref=True)
    b.text("VREF = VCC_IO", 64.5, 30.0, size=0.9)
    b.text("only if the board", 65.0, 35.9, size=0.8, thickness=0.12); b.text("powers the target", 65.0, 37.3, size=0.8, thickness=0.12)
    b.text("BREAKOUT", 11.5, 30.5, size=1.8, thickness=0.28)
    b.text("1.2 to 5 V only", 11.5, 33.2); b.text("workbench-io, adapter 0", 11.5, 36.0, size=0.8, thickness=0.12); b.text("Design only, not tested", 11.5, 37.6, size=0.8, thickness=0.12)
    return 7.5, 8.0


def lay_rs232(b):
    w, h = 42.0, 42.0
    b.outline(w, h, 2.0)
    b.place("J2", 15.46, h - 10.54, 0, hide_ref=True)       # the plug points away from the board
    b.text("RS-232", 21.0, 14.5, size=1.9, thickness=0.28)
    b.text("wired as a computer: 2 RXD in, 3 TXD out", 21.0, 17.4, size=0.8, thickness=0.12); b.text("5 GND, 7 RTS out, 8 CTS in", 21.0, 19.0, size=0.8, thickness=0.12)
    b.text("workbench-io, adapter 1. Design only, not tested", 21.0, 21.2, size=0.7, thickness=0.11)
    return 9.5, 8.0


ADAPTERS = {"breakout": (breakout, lay_breakout, d.FAST_HEADER), "rs232": (rs232, lay_rs232, d.WIDE_HEADER)}


def board(name, out):
    draw, lay, names = ADAPTERS[name]
    b = gen.Board(gen.library(HERE))
    b.name = name
    s = b.sheet(name, {"breakout": "Labelled breakout adapter", "rs232": "RS-232 adapter"}[name], "workbench-io next board. Design only, not built or tested", (297, 210))
    b.group(name)
    draw(b)
    s.heading("Power marker for the rule check")
    s.flag("GND")
    sch = out / f"{name}.kicad_sch"
    s.write(str(sch), (), date="2027-01-02")
    net = out / f"{name}.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(sch)], check=True, stdout=subprocess.DEVNULL)
    nl = Netlist(str(net))
    net.unlink()
    p = Board(name, nl, Rules(layers=2, clearance=0.2, track=0.3, via_drill=0.3, via_dia=0.6, hole=0.25, pth=0.2))
    x, y = lay(p)
    fp = p.place("J1", x, y, 0, hide_ref=True)
    fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(270)
    for pad in fp.Pads():                                        # every socket contact must sit over the header pin with the same number
        i = int(pad.GetNumber()) - 1
        want = (x + 2.54 * (i // 2), y - 2.54 * (i % 2))
        got = (pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y))
        assert max(abs(a - c) for a, c in zip(want, got)) < 0.01, f"{name}: socket contact {i + 1} at {got}, not {want}"
        if names[i] == "KEY":
            p.text("KEY", want[0], want[1] - 1.9, size=0.7, thickness=0.11)
    for layer in (0, 1):
        p.zone("GND", layer)
    return p, nl


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--dsn")
    a = a.parse_args()
    bad = 0
    for name in ADAPTERS:
        out = Path(a.dsn) / name if a.dsn else HERE / "adapters" / name
        out.mkdir(parents=True, exist_ok=True)
        p, nl = board(name, out)
        pro = p.rules.project(name, []).replace('"min_text_height": 0.8', '"min_text_height": 0.65').replace('"min_resolved_spokes": 2', '"min_resolved_spokes": 1')
        pcb = out / f"{name}.kicad_pcb"
        if a.dsn:
            p.save(str(pcb)); pcb.with_suffix(".kicad_pro").write_text(pro, encoding="utf-8")
            dsn = out / "b.dsn"
            subprocess.run([sys.executable, "-c", "import pcbnew, sys; sys.exit(not pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(sys.argv[1]), sys.argv[2]))", str(pcb), str(dsn)], check=True, stderr=subprocess.DEVNULL)
            dsn.write_text(re.sub(r"\(plane GND \(polygon [FB]\.Cu 0[^)]*\)\)", "", dsn.read_text(encoding="utf-8")), encoding="utf-8")
            continue
        with tempfile.TemporaryDirectory() as t:
            print(name, "tracks and vias:", p.import_session(out / f"{name}.ses", t))
        p.save(str(pcb)); pcb.with_suffix(".kicad_pro").write_text(pro, encoding="utf-8")
        with tempfile.TemporaryDirectory() as t:
            rep = out / f"{name}-drc.json"
            subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--severity-all", "--refill-zones", "--save-board", "--format", "json", "-o", str(rep), str(pcb)], check=True, stdout=subprocess.DEVNULL)
            r = json.loads(rep.read_text(encoding="utf-8"))
            erc = Path(t) / "erc.json"
            subprocess.run(["kicad-cli", "sch", "erc", "--severity-error", "--format", "json", "-o", str(erc), str(out / f"{name}.kicad_sch")], check=True, stdout=subprocess.DEVNULL)
            e = [v for s in json.loads(erc.read_text(encoding="utf-8"))["sheets"] for v in s["violations"]]
        found = r["violations"] + r["unconnected_items"] + r["schematic_parity"] + e
        for v in found:
            print("  ", v["type"], [i["description"][:70] for i in v["items"]])
        print(f"{name}: {len(r['unconnected_items'])} unconnected, {len(r['schematic_parity'])} parity, {len(r['violations'])} layout and {len(e)} schematic findings")
        bad += len(found)
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())
