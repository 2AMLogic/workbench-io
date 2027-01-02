"""The route of every emulator program through the next board, or the reason that it has none.

  routes.py           write routes.csv
  routes.py --check   fail if routes.csv is out of date, or if a route does not work in the gateware (needs Icarus Verilog)

Reads the signals of each program from docs/protocols.md and the contacts of each drawn adapter below. "routed" means that the
settings exist and that each signal passes in the right direction through gateware/router.v in simulation. It says nothing about
timing, levels or the protocol itself, and nothing has been built.
"""
import csv, io, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import design as d                                              # noqa: E402

DOC = HERE.parents[1] / "docs/protocols.md"
LOADER = 256                                                    # words of program memory in the emulator
ON = "1"                                                        # a pin that is held high, such as a driver's enable

# Contacts of the drawn adapters that differ from "the same pin": {board pin: emulator signal}. A tilde inverts
# A tuple is (signal, enable): the pin drives only while the second signal is 1
MAPS = {
    "sdi12": {"UIO0": ("UO0", "UO1"), "return": {"UI0": "UIO0"}},
    "modbus_rtu": {"UO0": "UO0", "UO1": "UO1", "UI0": "UI1"},
    "ssi": {"UO0": "UIO1", "UO1": ON, "UI1": "UIO0"},
    "endat": {"UO0": "UO0", "UO1": ON, "UO2": "UO1", "UO3": "UO2"},
    "i2s_tx": {"UIO0": "UO5", "UIO1": "UO7", "UIO3": "UO6"},
    "onewire_master": {"UIO0": "UIO3"},
    "swd_probe": {"UIO5": "UIO2", "UIO4": "UIO3"},
    "jtag_probe": {"UIO4": "UIO0", "UO0": "UIO1", "UI0": "UIO2", "UIO5": "UIO3"},
}
# Programs that also run on an adapter other than their own
ALSO = [(p, "RS-232", {"W0": "~UO0", "W2": ON}) for p in ("uart_tx", "uart_tx_115200", "uart_tx_9600")] + \
       [(p, "RS-232", {"W1": "~UI1", "W2": ON}) for p in ("uart_rx", "uart_rx_115200", "uart_rx_9600")]
DRAWN = {a["adapter"] for a in d.adapters() if a["set"]}


def signals():
    """{name: (words, {emulator pad: ('out' | 'in' | 'both', open drain)})}, as docs/protocols.md lists them."""
    text = DOC.read_text(encoding="utf-8")
    text = text[text.index("## README programs"):text.index("## Voltage references")]
    out = {}
    for name, words, lines in re.findall(r"^\| `([\w.]+)` \| \**(\d+)[ ×]*\**\s*\| [^|]* \| ([^|]*) \|", text, re.M):
        pads, every = {}, "both OD" in lines
        for part in re.split(r",\s*", lines):
            m = re.search(r"([→←↔])(UIO|UO|UI)(\d)(?:[–-](\d))?", part)
            if m:
                for n in range(int(m[3]), int(m[4] or m[3]) + 1):
                    pads[f"{m[2]}{n}"] = ({"→": "out", "←": "in", "↔": "both"}[m[1]], every or part.rstrip().endswith(" OD"))
        assert pads, f"{name}: no signals found"
        out[name.removesuffix(".asm")] = (int(words), pads)
    return out


def pad_modes(pads):
    """An open-drain output also needs the return path when released."""
    return {p: "both" if way == "out" and drain else way for p, (way, drain) in pads.items()}


def programs():
    """{name: (words, {emulator pad: 'out' | 'in' | 'both'})}. 'both' also covers an open-drain output."""
    return {name: (words, pad_modes(pads)) for name, (words, pads) in signals().items()}


def source(signal):
    """A source code of the routing logic towards a pin."""
    flip, signal = signal.startswith("~"), signal.lstrip("~")
    if signal == ON:
        return 0x20 | 31                                        # constant 0, inverted
    return 0x20 * flip | (0 if signal.startswith("UO") else 8) + int(signal[-1])


PIN = {**{f"UIO{n}": n for n in range(8)}, **{f"UO{n}": 8 + n for n in range(8)}, **{f"W{n}": 16 + n for n in range(4)}}
BACK = {**{f"UIO{n}": n for n in range(8)}, **{f"UO{n}": 8 + n for n in range(8)}, **{f"UI{n}": 16 + n for n in range(8)}, **{f"W{n}": 24 + n for n in range(4)}}


def settings(pads, where):
    """({address: value}, [(pin, emulator signal, kind, enable, inverted)]) or a ValueError."""
    table, flows, where = {}, [], dict(where)
    returns = where.pop("return", {})
    for pin, what in where.items():
        signal, enable = what if isinstance(what, tuple) else (what, None)
        pad, flip = signal.lstrip("~"), signal.startswith("~")
        kind = "out" if pad == ON else pads.get(pad)
        if kind is None:
            raise ValueError(f"{pad} is not a signal of the program")
        if kind in ("in", "both"):                              # towards the emulator
            to = (24 if pad.startswith("UI") and not pad.startswith("UIO") else 32) + int(pad[-1])
            table[to] = 0x20 * flip | BACK[pin]
        if kind != "in":
            if pin not in PIN:
                raise ValueError(f"{pin} is an input contact")
            table[PIN[pin]] = (0x80 if kind == "both" else 0x40) | source(signal)
            if enable:
                table[(40 if pin.startswith("UIO") else 48) + int(pin[-1])] = 0x80 | source(enable)
        flows.append((pin, pad, kind, enable, flip))
    for pad, pin in returns.items():
        table[24 + int(pad[-1])] = BACK[pin]
        flows.append((pin, pad, "in", None, False))
    missing = {p for p in pads if p not in {f[1] for f in flows} | {f[3] for f in flows}}
    if missing:
        raise ValueError(f"no contact for {', '.join(sorted(missing))}")
    return table, flows


def routes():
    """Rows of routes.csv, with the settings and signal flows of each routed one."""
    found, out = programs(), []
    place = {p: a["adapter"] for a in d.adapters() for p in a["programs"].split()} | {p: k for k, v in d.PORTS.items() for p in v.split()}
    for name, (words, pads) in found.items():
        for adapter, where in [(place[name], MAPS.get(name) or {p: p for p in pads})] + [(a, w) for p, a, w in ALSO if p == name]:
            row = {"program": name, "adapter": adapter, "words": words, "status": "routed", "reason": "", "route": ""}
            table, flows = {}, []
            if words > LOADER:
                row.update(status="refused", reason=f"{words} words, and the emulator holds {LOADER}")
            elif adapter == "RJ45":
                table = {20: 0x40, 22: 0x80 | 8}
                flows = [("TXP", "UO0", "out", None, False), ("TXN", "UIO0", "out", None, False)]
            elif adapter not in DRAWN:
                row.update(status="waiting", reason="its adapter is not drawn yet")
            else:
                table, flows = settings(pads, where)
            arrow = {"out": "→", "in": "←", "both": "↔"}
            row["route"] = ", ".join(f"{'inverted ' * flip}{'high' if pad == ON else pad}{arrow[kind]}{pin}{f' while {en}' if en else ''}" for pin, pad, kind, en, flip in flows)
            out.append((row, table, flows))
    return out


def text():
    f = io.StringIO()
    w = csv.DictWriter(f, ["program", "adapter", "words", "status", "reason", "route"], lineterminator="\n")
    w.writeheader()
    w.writerows(r for r, _, _ in routes())
    return f.getvalue()


def bench(rows):
    """A simulation that loads each route's settings and sends both levels along every signal, in each direction it has."""
    v = ["`timescale 1ns/1ps", "module test; reg clk = 0, en = 0; reg [7:0] uo = 0, us = 8'hff, ui = 0, xa = 0, xo = 0; reg [3:0] wr = 0; integer bad = 0, j;",
         "wire [7:0] ur, xui, qa, qo, da, dob, a, o; wire [3:0] we, ws, wl; wire tp, tn, al, mi, go; genvar g;",
         "generate for (g = 0; g < 8; g = g + 1) begin : c pullup(a[g]); pullup(o[g]); assign a[g] = qa[g] && en ? da[g] : 1'bz; assign a[g] = xa[g] ? 1'b0 : 1'bz; assign da[g] = qa[g] && en ? 1'bz : a[g];",
         "assign o[g] = qo[g] && en ? dob[g] : 1'bz; assign dob[g] = qo[g] && en ? 1'bz : o[g]; end endgenerate",
         "router r(clk, en, 1'b0, go, uo, us, ur, xui, da, qa, dob, qo, ui, we, ws, wl, wr, tp, tn, al, 1'b0, 1'b0, mi, 1'b1);",
         'task ok(input x, input [8*64:1] t); if (x !== 1) begin bad = bad + 1; $display("FAIL %0s", t); end endtask', "initial begin #1;"]
    emu = lambda p, x: f"{'us' if p.startswith('UIO') else 'uo'}[{p[-1]}] = {x};"
    for row, table, flows in rows:
        if row["status"] != "routed":
            continue
        name = f"{row['program']} {row['adapter']}"
        v.append("en = 0; uo = 0; us = 8'hff; ui = 0; xa = 0; wr = 0; for (j = 0; j < 64; j = j + 1) r.set[j] = (j >= 24 && j < 40) ? 8'h1f : 8'h00;")
        v += [f"r.set[{k}] = 8'h{x:02x};" for k, x in table.items()] + ["#10 en = 1; #10;"]
        for pin, pad, kind, enable, flip in flows:
            at = {"UI": f"ui[{pin[-1]}]", "W": f"wr[{pin[-1]}]"}.get(pin.rstrip("0123456789"))
            see = {"UIO": f"a[{pin[-1]}]", "UO": f"o[{pin[-1]}]", "W": f"(we[{pin[-1]}] && ws[{pin[-1]}])", "TXP": "tp", "TXN": "tn"}.get(pin.rstrip("0123456789"))
            heard = f"{'xui' if re.fullmatch(r'UI[0-7]', pad) else 'ur'}[{pad[-1]}]"
            if pad == ON:
                v.append(f'#10 ok({see} === 1, "{name}: {pin} high");')
            elif kind in ("out", "both"):
                if enable:
                    v.append(f'{emu(enable, 0)} {emu(pad, 0)} #10 ok({see} === 1, "{name}: {pin} released"); {emu(enable, 1)}')
                for x in (0, 1, 0, 1):
                    v.append(f'{emu(pad, x)} #10 ok({see} === {x ^ flip}, "{name}: {pad} to {pin}");')
                if enable:
                    v.append(f"{emu(enable, 0)} #10;")
            if kind in ("in", "both"):
                for x in (0, 1, 0, 1):
                    drive = f"{at} = {x};" if at else f"xa[{pin[-1]}] = {1 - x};"
                    v.append(f'{drive} #10 ok({heard} === {x ^ flip}, "{name}: {pin} to {pad}");')
    v.append('if (bad == 0) $display("PASS"); $finish; end endmodule')
    return "\n".join(v) + "\n"


def simulate(rows):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "b.v"
        f.write_text(bench(rows), encoding="utf-8")
        subprocess.run(["iverilog", "-g2012", "-I", str(HERE / "gateware"), "-o", f"{t}/a", str(HERE / "gateware/router.v"), str(f)], check=True)
        return subprocess.run(["vvp", f"{t}/a"], capture_output=True, text=True, check=True).stdout


def summary():
    """Lines for docs/next-board.md."""
    rows = [r for r, _, _ in routes()]
    own = {r["program"]: r for r in rows}
    n = lambda s: sum(1 for r in own.values() if r["status"] == s)
    big = [r["program"] for r in own.values() if r["status"] == "refused"]
    return ["| Status | Programs | Meaning |", "|---|---:|---|",
            f"| Routed | {n('routed')} | The adapter is drawn, and every signal passes the right way in the gateware simulation. Timing and levels are not part of this check |",
            f"| Waiting | {n('waiting')} | The adapter is planned but not drawn |",
            f"| Refused | {n('refused')} | The program is longer than the {LOADER} words that the emulator holds |", "",
            f"Refused: {', '.join(f'`{p}`' for p in big)}."]


def main():
    f = HERE / "routes.csv"
    if "--check" not in sys.argv:
        f.write_text(text(), encoding="utf-8")
        return 0
    if f.read_text(encoding="utf-8") != text():
        print("routes.csv is out of date"); return 1
    out = simulate(routes())
    print(out.strip())
    return int(not out.startswith("PASS"))


if __name__ == "__main__":
    raise SystemExit(main())
