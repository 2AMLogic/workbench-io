#!/usr/bin/env python3
"""Draw the eight adapters that ship with the next board. Runs on KiCad's Python (pcbnew).

  adapter_boards.py --dsn FOLDER   write the unrouted boards for Freerouting
  adapter_boards.py                write adapters/<name>/ with the routing saved there, and check it

Design only. Nothing has been built or tested. Each adapter lies over the board's front edge, with its socket underneath.
The top is the only side for a machine, so it has the fiducials. The socket underneath, J1, is through-hole and is soldered by hand.
"""
import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout                                                   # noqa: E402  sets the footprint path
import pcbnew                                                   # noqa: E402
import design as d                                              # noqa: E402
import generate as gen                                          # noqa: E402
from kicpcb import Board, Netlist, Rules, mark_faults, write_footprint_table     # noqa: E402

G = "Connector_Generic:"
SOCKET = "Connector_PinSocket_2.54mm:PinSocket_2x{}_P2.54mm_Vertical"
PINS = "Connector_PinHeader_2.54mm:PinHeader_{}_P2.54mm_Vertical"
DE9 = "Connector_Dsub:DSUB-9_Pins_Horizontal_P2.77x2.84mm_EdgePinOffset7.70mm_Housed_MountingHolesOffset9.12mm"
TERMINAL = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-8-3.5-H_1x08_P3.50mm_Horizontal"
TERMS = ["GND", "UIO0", "UIO1", "UO0", "UI0", "VREF", "VCC_IO", "5V_SW"]
DB9 = {2: "W1", 3: "W0", 5: "GND", 7: "W2", 8: "W3"}


def header(b, names, grounded):
    """The connector that meets the board's header: a socket for the fast one, shrouded pins for the wide one. Grounded ID contacts name the adapter; the others stay open."""
    nets = {i + 1: None if n == "KEY" or n.startswith("ID") and int(n[2:]) not in grounded else "GND" if n.startswith("ID") else n for i, n in enumerate(names)}
    n = len(names) // 2
    if names is d.WIDE_HEADER:
        return b.conn(f"{G}Conn_02x{n}_Odd_Even", nets, "To the board, underside. Cut pin 12", f"Connector_IDC:IDC-Header_2x{n}_P2.54mm_Vertical", "SBH11-PBPC-D10-ST-BK")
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


def terminals(b, names, title):
    n = len(names)
    b.conn(f"{G}Conn_01x{n:02d}", {k + 1: x for k, x in enumerate(names)}, title, f"TerminalBlock_Phoenix:TerminalBlock_Phoenix_PT-1,5-{n}-3.5-H_1x{n:02d}_P3.50mm_Horizontal", {3: "1984620", 6: "1984659"}[n])


def jumper(b, one, two, title):
    b.conn(f"{G}Conn_01x02", {1: one, 2: two}, title, PINS.format("1x02"), "TSW-102-07-G-S")


def rs485(b):
    """Drawn with the MAX3485 symbol, which has the same pins. Two transceivers on the pin supply, so their logic levels match the board's at 3.3 or 5 V. Drivers are off until asked."""
    header(b, d.FAST_HEADER, {2})
    for k, (data, enable, heard) in enumerate((("UO0", "UO1", "UI0"), ("UO2", "UO3", "UI1")), 1):
        b.conn("Interface_UART:MAX3485", {1: heard, 2: "GND", 3: enable, 4: data, 5: "GND", 6: f"A{k}", 7: f"B{k}", 8: "VCC_IO"}, "THVD1450D", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "THVD1450DR", prefix="U")
        b.c("VCC_IO", "100nF")
        b.r(enable, "GND", "10k", gen.R0603)
        b.r(f"A{k}", f"TERM{k}", "120", gen.R1206)
        jumper(b, f"TERM{k}", f"B{k}", f"End of cable, pair {k}")
    b.c("VCC_IO", "4.7uF")
    terminals(b, ["A1", "B1", "GND", "A2", "B2", "GND"], "RS-485 and RS-422")


def can(b):
    """One transceiver: 5 V for the bus, and the pin supply for its logic side."""
    header(b, d.FAST_HEADER, {3})
    b.conn("Connector:DE9_Pins_MountingHoles", {**{k: {2: "CANL", 3: "GND", 7: "CANH"}.get(k) for k in range(1, 10)}, "SH": "GND"}, "CAN", DE9, "DE-9 plug, right angle, board locks")
    b.conn("Interface_CAN_LIN:TJA1051T-3", {1: "UO0", 2: "GND", 3: "5V_SW", 4: "UI0", 5: "VCC_IO", 6: "CANL", 7: "CANH", 8: "GND"}, "TCAN1044VD", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "TCAN1044VDR", prefix="U")
    b.c("5V_SW", "100nF"); b.c("5V_SW", "4.7uF"); b.c("VCC_IO", "100nF")
    b.r("UO0", "VCC_IO", "10k", gen.R0603)
    b.r("CANH", "TERM", "120", gen.R1206)
    jumper(b, "TERM", "CANL", "End of cable")
    terminals(b, ["CANH", "GND", "CANL"], "CAN")


def onewire(b):
    header(b, d.FAST_HEADER, {4})
    b.conn(f"{G}Conn_01x06", {1: None, 2: "GND", 3: "UIO0", 4: "GND", 5: None, 6: None}, "1-Wire socket", "Connector_RJ:RJ12_Amphenol_54601-x06_Horizontal", "54601-906WPLF")
    b.r("UIO0", "VCC_IO", "4.7k", gen.R0603)
    terminals(b, ["VCC_IO", "UIO0", "GND"], "1-Wire")


def pmod(b):
    header(b, d.FAST_HEADER, {2, 5, 6})
    row = {1: "UIO0", 2: "UIO1", 3: "UIO2", 4: "UIO3", 5: "GND", 6: "VCC_IO", 7: "UIO4", 8: "UIO5", 9: "UIO6", 10: "UIO7", 11: "GND", 12: "VCC_IO"}
    # Seen from the front, Pmod contact 1 is at the upper right and 7 below it. The footprint counts from the left, and its odd
    # pads, the row away from the opening, are the upper contacts
    b.conn(f"{G}Conn_02x06_Odd_Even", {**{13 - 2 * k: row[k] for k in range(1, 7)}, **{14 - 2 * k: row[k + 6] for k in range(1, 7)}}, "PMOD",
           "Connector_PinSocket_2.54mm:PinSocket_2x06_P2.54mm_Horizontal", "SSW-106-02-G-D-RA")
    b.c("VCC_IO", "4.7uF")


def qwiic(b):
    header(b, d.FAST_HEADER, {3, 4, 5})
    b.conn("Connector_Generic_MountingPin:Conn_01x04_MountingPin", {1: "GND", 2: "VCC_IO", 3: "UIO3", 4: "UIO2", "MP": "GND"}, "QWIIC",
           "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal", "SM04B-SRSS-TB")
    b.c("VCC_IO", "4.7uF")


def arm(b):
    """The target powers itself: its reference comes in on contact 1 and no supply goes out."""
    header(b, d.FAST_HEADER, {3, 4, 6})
    b.conn(f"{G}Conn_02x05_Odd_Even", {1: "VREF", 2: "UIO4", 3: "GND", 4: "UIO5", 5: "GND", 6: "UI0", 7: None, 8: "UO0", 9: "GND", 10: "UO1"}, "ARM DEBUG",
           "Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD", "FTSH-105-01-L-DV-K")


def lay_pmod(b):
    w, h = 75.5, 32.0
    b.outline(w, h, 2.0)
    j = b.place("J2", 20.0, h - 13.4, 90, hide_ref=True)
    at = {p.GetNumber(): p.GetPosition() for p in j.Pads()}
    nets = {p.GetNetname(): p.GetPosition() for p in j.Pads()}
    assert nets["UIO0"] == max((v for k, v in at.items()), key=lambda v: (v.x, -v.y)), "Pmod contact 1 is not at the upper right"
    b.text("1", 34.6, h - 13.4, size=1.0); b.text("6", 18.0, h - 13.4, size=1.0)
    b.place("C1", 41.0, 19.0, 90, hide_ref=True)
    marks(b, w, h, "2 5 6", "Pmod", "SPI: UIO0 CS, UIO1 MOSI,", "UIO2 MISO, UIO3 SCLK", "3.3 V only", at=46.0)
    return 7.5, 8.0


def lay_qwiic(b):
    w, h = 75.5, 26.0
    b.outline(w, h, 2.0)
    b.place("J2", 34.0, h - 4.2, 0, hide_ref=True)
    b.place("C1", 40.5, h - 5.5, 90, hide_ref=True)
    marks(b, w, h, "3 4 5", "Qwiic", "3.3 V only", "UIO3 data, UIO2 clock")
    return 7.5, 8.0


def lay_arm(b):
    w, h = 75.5, 28.0
    b.outline(w, h, 2.0)
    b.place("J2", 34.0, 19.5, 0, hide_ref=True)
    b.text("1", 30.0, 15.6, size=1.0)
    marks(b, w, h, "3 4 6", "Arm debug", "the target powers itself", "SWD and JTAG")
    return 7.5, 8.0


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


def marks(b, w, h, number, name, *lines, at=16.0):
    b.text(name, w - 3.0 - 0.53 * 1.9 * len(name), 13.5, size=1.9, thickness=0.28)
    for k, t in enumerate(lines):
        b.text(t, w - 2.5 - 0.46 * 0.85 * len(t), 16.2 + 1.5 * k, size=0.85, thickness=0.12)
    b.text(f"workbench-io, adapter {number}", at, h - 2.8, size=0.8, thickness=0.12); b.text("Design only, not tested", at, h - 1.5, size=0.8, thickness=0.12)


def lay_rs485(b):
    w, h = 75.5, 38.0
    b.outline(w, h, 2.0)
    for k, x in enumerate((12.0, 33.0)):
        b.place(f"U{k + 1}", x, 17.0, 0, hide_ref=True)
        b.place(f"C{k + 1}", x + 1.5, 12.6, 0, hide_ref=True)
        b.place(f"R{2 * k + 1}", x - 6.0, 17.0, 90, hide_ref=True)
        b.place(f"R{2 * k + 2}", x + 7.5, 17.0, 90, hide_ref=True)
        b.place(f"J{k + 2}", x + 11.0, 15.8, 0, hide_ref=True)
        b.text(f"120 R, pair {k + 1}", x + 9.5, 21.2, size=0.8, thickness=0.12)
    b.place("C3", 8.0, 24.0, 0, hide_ref=True)
    b.place("J4", 29.0, h - 6.5, 0, hide_ref=True)
    for k, n in enumerate(("A1+", "B1-", "GND", "A2+", "B2-", "GND")):
        b.text(n, 29.0 + 3.5 * k, h - 11.0, size=0.85, thickness=0.12)
    marks(b, w, h, 2, "RS-485/422", "set VCC_IO to 3.3 or 5 V", "1: UO0 data, UO1 on, UI0 in", "2: UO2 data, UO3 on, UI1 in")
    b.text("fit a jumper only at", 62.0, 27.0, size=0.85, thickness=0.12); b.text("the end of the cable", 62.0, 28.5, size=0.85, thickness=0.12)
    return 7.5, 8.0


def lay_can(b):
    w, h = 75.5, 42.0
    b.outline(w, h, 2.0)
    b.place("J2", 17.0, h - 10.54, 0, hide_ref=True)
    b.place("U1", 31.0, 17.0, 0, hide_ref=True)
    b.place("C1", 25.5, 16.0, 90, hide_ref=True); b.place("C2", 23.0, 16.0, 90, hide_ref=True); b.place("C3", 31.0, 12.6, 0, hide_ref=True)
    b.place("R1", 20.5, 16.0, 90, hide_ref=True)
    b.place("R2", 43.0, 21.5, 90, hide_ref=True); b.place("J3", 46.5, 20.3, 0, hide_ref=True)
    b.text("120 R", 50.5, 21.0, size=0.85, thickness=0.12); b.text("end of cable", 53.8, 22.5, size=0.85, thickness=0.12)
    b.place("J4", 52.0, h - 6.5, 0, hide_ref=True)
    for k, n in enumerate(("H", "GND", "L")):
        b.text(n, 52.0 + 3.5 * k, h - 11.0, size=1.0)
    b.text("2 L   3 GND   7 H", 10.0, 24.0, size=0.85, thickness=0.12)
    b.text("CAN", w - 7.0, 13.5, size=1.9, thickness=0.28)
    b.text("UO0 to the bus, UI0 from it", w - 13.5, 16.2, size=0.85, thickness=0.12); b.text("needs 5V_SW and VCC_IO", w - 12.5, 17.7, size=0.85, thickness=0.12)
    b.text("workbench-io, adapter 3", 64.0, 27.0, size=0.8, thickness=0.12); b.text("Design only, not tested", 64.0, 28.4, size=0.8, thickness=0.12)
    return 7.5, 8.0


def lay_onewire(b):
    w, h = 75.5, 36.0
    b.outline(w, h, 2.0)
    b.place("J2", 30.0, h - 17.0, 0, hide_ref=True)
    b.place("R1", 46.0, 20.0, 90, hide_ref=True)
    b.place("J3", 49.0, h - 6.5, 0, hide_ref=True)
    for k, n in enumerate(("VCC", "DATA", "GND")):
        b.text(n, 49.0 + 3.5 * k, h - 11.0, size=0.85, thickness=0.12)
    marks(b, w, h, 4, "1-Wire", "data on UIO0, 4.7 k pull-up", "socket: 3 data, 2 and 4 GND", "set VCC_IO to 3.3 or 5 V")
    return 7.5, 8.0


ADAPTERS = {"breakout": (breakout, lay_breakout, d.FAST_HEADER), "rs232": (rs232, lay_rs232, d.WIDE_HEADER),
            "rs485": (rs485, lay_rs485, d.FAST_HEADER), "can": (can, lay_can, d.FAST_HEADER), "onewire": (onewire, lay_onewire, d.FAST_HEADER),
            "pmod": (pmod, lay_pmod, d.FAST_HEADER), "qwiic": (qwiic, lay_qwiic, d.FAST_HEADER), "arm": (arm, lay_arm, d.FAST_HEADER)}


def schematic(name, out):
    """Write out/<name>.kicad_sch. contact_maps.py compares it with the saved one."""
    b = gen.Board(gen.library(HERE))
    b.name = name
    s = b.sheet(name, {"breakout": "Labelled breakout adapter", "rs232": "RS-232 adapter", "rs485": "RS-485 and RS-422 adapter", "can": "CAN adapter", "onewire": "1-Wire adapter",
                       "pmod": "Pmod adapter", "qwiic": "Qwiic adapter", "arm": "Arm debug adapter"}[name], "workbench-io next board. Design only, not built or tested", (297, 210))
    b.group(name)
    ADAPTERS[name][0](b)
    s.heading("Power marker for the rule check")
    for net in {"rs485": ("GND", "VCC_IO"), "can": ("GND", "VCC_IO", "5V_SW")}.get(name, ("GND",)):
        s.flag(net)
    sch = out / f"{name}.kicad_sch"
    s.write(str(sch), (), date="2027-01-02")
    return sch


def board(name, out):
    _, lay, names = ADAPTERS[name]
    sch = schematic(name, out)
    net = out / f"{name}.net"
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(net), str(sch)], check=True, stdout=subprocess.DEVNULL)
    nl = Netlist(str(net))
    net.unlink()
    p = Board(name, nl, Rules(layers=2, clearance=0.2, track=0.3, via_drill=0.3, via_dia=0.6, hole=0.25, pth=0.2))
    x, y = lay(p)
    w, h = p.width, p.height
    p.fiducials([(4, 4), (w - 4, 4), (3.5, 34) if name == "rs232" else (4, h - 4)])      # the RS-232 plug takes up both front corners
    wide = names is d.WIDE_HEADER                               # numbered from the right, like the socket that it enters
    x, way = (x + 2.54 * (len(names) // 2 - 1), -1) if wide else (x, 1)
    fp = p.place("J1", x, y, 0, hide_ref=True)
    fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(90 if wide else 270)
    for pad in fp.Pads():                                        # every socket contact must sit over the header pin with the same number
        i = int(pad.GetNumber()) - 1
        want = (x + way * 2.54 * (i // 2), y - 2.54 * (i % 2))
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
            # In a copy of the project, with a table of the libraries used here: the result then does not depend on this computer's own table
            rep = out / f"{name}-drc.json"
            for f in (pcb, pcb.with_suffix(".kicad_pro"), out / f"{name}.kicad_sch"):
                shutil.copy(f, t)
            write_footprint_table(Path(t) / "fp-lib-table", p.libdirs)
            subprocess.run(["kicad-cli", "pcb", "drc", "--schematic-parity", "--severity-all", "--refill-zones", "--save-board", "--format", "json", "-o", str(rep), str(Path(t) / pcb.name)], check=True, stdout=subprocess.DEVNULL)
            shutil.copy(Path(t) / pcb.name, pcb)
            r = json.loads(rep.read_text(encoding="utf-8"))
            erc = Path(t) / "erc.json"
            subprocess.run(["kicad-cli", "sch", "erc", "--severity-error", "--format", "json", "-o", str(erc), str(out / f"{name}.kicad_sch")], check=True, stdout=subprocess.DEVNULL)
            e = [v for s in json.loads(erc.read_text(encoding="utf-8"))["sheets"] for v in s["violations"]]
        found = r["violations"] + r["unconnected_items"] + r["schematic_parity"] + e
        for v in found:
            print("  ", v["type"], [i["description"][:70] for i in v["items"]])
        print(f"{name}: {len(r['unconnected_items'])} unconnected, {len(r['schematic_parity'])} parity, {len(r['violations'])} layout and {len(e)} schematic findings")
        faults = mark_faults(pcbnew.LoadBoard(str(pcb)))
        for fault in faults:
            print("  ", fault)
        bad += len(found) + len(faults)
    return int(bad > 0)


if __name__ == "__main__":
    raise SystemExit(main())
