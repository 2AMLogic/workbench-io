#!/usr/bin/env python3
"""What one user grant may switch on: one entry for each adapter and exact program that has a traced route.

  grants.py           write grants.csv, gateware/grants.vh and gateware/routes.vh
  grants.py --check   exit 1 if an entry breaks a rule, or if a written file is out of date

The guard checks each request against grants.vh. The routing logic compares its settings with routes.vh and tells the guard which
entry they belong to. Rules and limits: docs/grants.md. Design and simulation only. Nothing has been built.
"""
import csv, hashlib, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check, contact_maps, design as d, routes                 # noqa: E402

LOOSE = 0x80                                                    # an entry with this bit: the same program on loose wires, no adapter fitted
# The numbers of the entries, written by hand, so that a path never becomes available only because a map or a route was added.
# check() compares this list with the evidence. Never give a number to another program
NUMBERS = {
    "Labelled breakout": (0x01, "uart_tx uart_tx_115200 uart_tx_9600 uart_rx uart_rx_115200 uart_rx_9600 ws2812 sent dshot600 quadrature mdio dht22 sdi12 "
                                "quad_decode spi_monitor wwvb dcf77 msf pocsag aiken"),
    "RS-485 and RS-422": (0x20, "modbus_rtu ssi endat"),
    "CAN": (0x28, "can_2a"),
    "1-Wire": (0x30, "onewire_master teds microlan"),
    "Pmod": (0x38, "spi_mode0 spi_mode1 spi_mode2 spi_mode3 spi_mode0_burst3 i2s_tx"),
    "Qwiic": (0x40, "i2c_std i2c_fast i2c_std_sr i2c_std_sr_poll i2c_fast_sr i2c_fast_sr_poll"),
    "Arm debug": (0x48, "swd_probe jtag_probe"),
    "RS-232": (0x50, "uart_tx_115200 uart_tx_9600 uart_rx_115200 uart_rx_9600"),
    "RJ45": (0x58, "eth_10bt_p eth_10bt_n"),
}
# Where the reference voltage comes from. The number is the mode field of a request
MODES = {"vcc_hv": 0, "external": 1, "board": 2, "mark": 3}
# Levels in units of 0.1 V. "board": the board supplies VCC_IO. "external": the target supplies the reference on fast contact 39
BOARD_MIN = 25                                                  # the switch is not used below 2.5 V: docs/next-board.md, Power
MODE_LEVELS = {
    "Labelled breakout": {"board": (25, 50), "external": (12, 50)},
    "RS-485 and RS-422": {"board": (30, 50)},                   # THVD1450 VCC 3 to 5.5 V: SLLSEY3E p9
    "CAN": {"board": (25, 50)},                                 # TCAN1044V VIO 1.7 to 5.5 V: SLLSFG2 p4
    "1-Wire": {"board": (30, 50)},                              # DS18B20 3 to 5.5 V: Rev 6, p2
    "Pmod": {"board": (33, 33)}, "Qwiic": {"board": (33, 33)},
    "Arm debug": {"external": (12, 50)},
    "RS-232": {"mark": (0, 0)},
    "RJ45": {"external": (33, 33)},                             # docs/contact-maps.md, RJ45
    "Loose wires": {"external": (12, 50)},
}
PROGRAM_LEVEL = {"ws2812": 50, "sdi12": 50}                     # contact-maps.json, equipment: both need 5 V levels
# Largest current of the parts on the adapter itself, mA at the header: (VCC_IO, 5V_SW)
#   RS-485: two THVD1450, each 3 mA (SLLSEY3E p10) and 60 mA into the bus (p9)
#   CAN: TCAN1044V 130 mA with a shorted bus, 80 mA without, and 0.3 mA on VIO (SLLSFG2 p5). 10 k from UO0 to VCC_IO: 0.5 mA
#   1-Wire: 4.7 k pull-up at 5 V, 1.1 mA
ADAPTER_LOAD = {"RS-485 and RS-422": (126, 0), "CAN": (1, 130), "1-Wire": (2, 0)}
NEEDS_5V = {"CAN"}                                              # the bus side of its converter
# Limits of the fast supplies, mA at the header
RAIL_MAX = {"VCC_IO": 380, "5V_SW": 475}                        # lowest current limit of each switch: TPS22950C with 2.21 k, SLVSFJ2B p6. TPS2553 with 49.9 k, SLVS841G p7
SHARED_MAX = 500                                                # both together, also with the power input (Robb's proposal in issue 92)
PAIRS = ()                                                      # rules for one adapter on both headers. None: see docs/grants.md

COLUMNS = ["entry", "loose_entry", "program", "adapter", "variant", "words", "status", "reason", "fast_id", "wide_id", "modes", "level_V", "supplies", "adapter_VCC_IO_mA", "adapter_5V_SW_mA",
           "target_VCC_IO_mA", "target_5V_SW_mA", "target_VCC_IO_usb_mA", "target_5V_SW_usb_mA", "route"]


def usb_max():
    """mA of 5V_IO left for the fast supplies on USB alone. No entry runs the RS-232 drivers and a fast supply together."""
    return int(check.headroom(rs232=False))


def usb_cost(ma):
    """5V_IO current for a VCC_IO current, as the guard works it out: never below ma / 0.88, which is the converter at 5 V out."""
    return ma + (ma >> 3) + (ma >> 6) + 2 if ma else 0


def evidence():
    """Every path in routes.csv and the contact maps: [(program, adapter, variant, words, reason it is unavailable or "", route, settings)]"""
    maps = contact_maps.load(contact_maps.MAPS.read_text(encoding="utf-8"))
    found = {}
    for name, entry in maps["programs"].items():
        for p in [entry["primary"], *entry.get("alternatives", [])]:
            found[contact_maps.norm(name), p["adapter"], p.get("variant", "")] = p
    out, seen = [], set()
    for row, table, _ in routes.routes():
        mine = [(k, p) for k, p in found.items() if k[:2] == (row["program"], row["adapter"])] or [((row["program"], row["adapter"], ""), None)]
        for key, p in mine:
            seen.add(key)
            if row["status"] != "routed":
                why = row["reason"]
            elif p is None:
                why = "no contact map"
            elif p["contacts"] != "traced":
                why = f"contacts are {p['contacts']}: {p.get('missing', 'no reason given')}"
            elif p["disposition"] != "available" or p["electrical"] == "blocked":
                why = p.get("reason", p["disposition"])
            else:
                why = ""
            out.append((*key, row["words"], why, row["route"], table))
    assert seen >= set(found), f"contact maps without a route row: {sorted(set(found) - seen)}"
    return out


def straight(adapter):
    """Does every signal go through the adapter as a plain wire? Only then does the same route make sense without it."""
    maps = contact_maps.load(contact_maps.MAPS.read_text(encoding="utf-8"))
    a = maps["adapters"][adapter]
    return a["header"] == "fast" and all(c["conversion"].startswith("none, a wire") for c in a["channels"].values())


def entries():
    """The entries of the tables. One dictionary each."""
    numbers = {(p, adapter): first + i for adapter, (first, names) in NUMBERS.items() for i, p in enumerate(names.split())}
    rows = {a["adapter"]: a for a in d.adapters()}
    maps = contact_maps.load(contact_maps.MAPS.read_text(encoding="utf-8"))
    out = []
    for program, adapter, _, words, _, _, table in evidence():
        n = numbers.get((program, adapter))
        if n is None:
            continue
        a = rows.get(adapter)
        rails = maps["adapters"][adapter]["rails"]
        feeds = {x for x in ("VCC_IO", "5V_SW") if rails.get(x, {}).get("targets")}         # supplies that reach the target's connector
        code = d.code(a) if a else 0
        supplies = {x for x in (a["supplies"].split() if a else ()) if x == "VCC_IO" or x in feeds or adapter in NEEDS_5V}
        load = ADAPTER_LOAD.get(adapter, (0, 0))
        level = lambda who: {m: (PROGRAM_LEVEL[program],) * 2 if program in PROGRAM_LEVEL else v for m, v in MODE_LEVELS[who].items()}
        e = {"entry": n, "program": program, "adapter": adapter, "words": words, "fast": code if a and a["header"] != "wide" else 0, "wide": code if a and a["header"] != "fast" else 0,
             "modes": level(adapter), "supplies": supplies, "needs": supplies & {"5V_SW"} if adapter in NEEDS_5V else set(), "feeds": feeds, "low": bool(a) and a["volts"] == "3.3", "load": load,
             "table": table | ({21: 1} if "mark" in MODE_LEVELS[adapter] else {})}
        out.append(e)
        if adapter != "RJ45" and straight(adapter):
            out.append(e | {"entry": LOOSE | n, "adapter": "Loose wires", "fast": 0, "wide": 0, "modes": level("Loose wires"), "supplies": set(), "needs": set(), "feeds": set(), "low": False, "load": (0, 0)})
    return sorted(out, key=lambda e: e["entry"])


def target_max(e, usb):
    """Largest target load of each supply alone, mA: {"VCC_IO", "5V_SW"}. The other supply carries only the adapter."""
    out = {}
    for i, rail in enumerate(("VCC_IO", "5V_SW")):
        best = 0
        for ma in range(0, RAIL_MAX[rail] - e["load"][i] + 1) if rail in e["supplies"] & e["feeds"] else ():
            io_, five = (e["load"][k] + ma * (k == i) for k in (0, 1))
            if io_ + five <= SHARED_MAX and (not usb or usb_cost(io_) + five <= usb_max()):
                best = ma
        out[rail] = best
    return out


def problems(table=None):
    """Every rule that an entry breaks."""
    table = entries() if table is None else table
    bad = list(d.check())
    need = lambda ok, text: None if ok else bad.append(text)
    why = {(p, a): w for p, a, v, _, w, _, _ in evidence() if not v}
    listed = [(p, a) for a, (_, names) in NUMBERS.items() for p in names.split()]
    for key in listed:
        need(key in why, f"{key}: numbered, but there is no such path")
        need(not why.get(key), f"{key}: numbered, but unavailable: {why.get(key)}")
    for key, w in why.items():
        need(w or key in listed, f"{key}: traced and routed, but it has no number")
    numbers = [e["entry"] for e in table]
    need(len(set(numbers)) == len(numbers), "two entries have the same number")
    rows = {a["adapter"]: a for a in d.adapters()}
    owner = {}
    for e in table:
        at = f"entry {e['entry']:02x}, {e['program']} on {e['adapter']}"
        need(0 < e["entry"] < 256 and e["entry"] & ~LOOSE, f"{at}: no such number")
        need(bool(e["entry"] & LOOSE) == (e["adapter"] == "Loose wires"), f"{at}: only loose wires have bit 7")
        need(e["words"] <= routes.LOADER, f"{at}: the loader refuses {e['words']} words")
        need(not (e["fast"] and e["wide"]) or (e["adapter"] in PAIRS), f"{at}: uses both headers, and no pairing rule is declared")
        if e["adapter"] in ("Loose wires", "RJ45"):
            need(not e["fast"] and not e["wide"] and not e["supplies"], f"{at}: no adapter, so no ID and no supply")
        else:
            a = rows[e["adapter"]]
            need((e["fast"] or e["wide"]) == d.code(a), f"{at}: not the ID of this adapter")
            need(owner.setdefault((e["fast"], e["wide"]), e["adapter"]) == e["adapter"], f"{at}: shares its ID with {owner[e['fast'], e['wide']]}")
            need(e["supplies"] <= set(a["supplies"].split()), f"{at}: a supply that adapters.csv does not allow")
            need(e["low"] == (a["volts"] == "3.3"), f"{at}: 3.3 V limit differs from adapters.csv")
        for rail in e["supplies"]:
            header = d.WIDE_HEADER if rail == "VCC_HV" else d.FAST_HEADER
            need(header.count(rail) >= 2, f"{at}: {rail} has {header.count(rail)} contact, and two are asked for (docs/grants.md, decisions)")
        need(e["modes"] and set(e["modes"]) <= set(MODES), f"{at}: no reference mode")
        need(("board" in e["modes"]) == ("VCC_IO" in e["supplies"]), f"{at}: board mode and the VCC_IO permission do not agree")
        need(("vcc_hv" in e["modes"]) == ("VCC_HV" in e["supplies"]), f"{at}: VCC_HV mode and permission do not agree")
        need(e["needs"] <= e["supplies"] and (not e["needs"] or set(e["modes"]) == {"board"}), f"{at}: needs a supply that it may not have")
        for m, (low, high) in e["modes"].items():
            floor, top = {"board": (BOARD_MIN, 50), "external": (12, 50)}.get(m, (0, 0))
            need(floor <= low <= high <= (33 if e["low"] else top), f"{at}: level {low / 10} to {high / 10} V in {m} mode")
        io_, five = e["load"]
        need(io_ <= RAIL_MAX["VCC_IO"] and five <= RAIL_MAX["5V_SW"] and io_ + five <= SHARED_MAX and usb_cost(io_) + five <= usb_max(), f"{at}: the adapter alone exceeds a supply limit")
        need((not io_ or "VCC_IO" in e["supplies"]) and (not five or "5V_SW" in e["needs"]), f"{at}: an adapter load on a supply that it does not have")
        need(e["table"] and all(0 <= k < 62 and k != 23 for k in e["table"]), f"{at}: no route")
    need(SHARED_MAX <= sum(RAIL_MAX.values()) and SHARED_MAX <= 1000, "the shared limit is above what check.py budgets for")
    return bad


# --- what the gateware reads

def digest(table):
    """One byte that differs, 255 times in 256, when the guard and the routing logic were built from different tables."""
    text = repr([sorted((k, sorted(v.items()) if isinstance(v, dict) else sorted(v) if isinstance(v, set) else v) for k, v in e.items()) for e in table]) + repr((RAIL_MAX, SHARED_MAX, usb_max()))
    return hashlib.sha256(text.encode()).digest()[0]


HEAD = "// Written by hardware/next-board/grants.py. Do not edit"
FIELDS = [("fast", 7), ("wide", 7), ("modes", 4), ("may5", 1), ("need5", 1), ("feed5", 1), ("feedio", 1), ("low", 1), ("blo", 6), ("bhi", 6), ("elo", 6), ("ehi", 6), ("aio", 8), ("a5", 8)]
WIDTH = sum(n for _, n in FIELDS)


def packed(e):
    """The guard's fields of an entry, as Verilog."""
    none = (63, 0)                                              # no level fits
    (blo, bhi), (elo, ehi) = e["modes"].get("board", none), e["modes"].get("external", none)
    v = {"fast": e["fast"], "wide": e["wide"], "modes": sum(1 << MODES[m] for m in e["modes"]), "may5": "5V_SW" in e["supplies"], "need5": "5V_SW" in e["needs"],
         "feed5": "5V_SW" in e["feeds"], "feedio": "VCC_IO" in e["feeds"], "low": e["low"], "blo": blo, "bhi": bhi, "elo": elo, "ehi": ehi, "aio": e["load"][0], "a5": e["load"][1]}
    assert all(int(v[k]) < 1 << n for k, n in FIELDS), e
    return "{" + ", ".join(f"{n}'d{int(v[k])}" if k not in ("fast", "wide", "modes") else f"{n}'h{v[k]:x}" for k, n in FIELDS) + "}"


def guard_vh(table):
    out = [HEAD, "// {" + ", ".join(f"{k} [{n}]" for k, n in FIELDS) + "}", f"localparam [7:0] POLICY = 8'h{digest(table):02x};", f"localparam GRANT = {WIDTH};",
           f"localparam [11:0] IO_MAX = {RAIL_MAX['VCC_IO']}, V5_MAX = {RAIL_MAX['5V_SW']}, SHARED_MAX = {SHARED_MAX}, USB_MAX = {usb_max()};   // mA",
           f"function [{WIDTH}:0] grant_of(input [7:0] who);           // {{there is such an entry, its fields}}", "    case (who)"]
    groups = {}
    for e in table:
        groups.setdefault(packed(e), []).append(e)
    for fields, same in groups.items():
        out.append(f"        {', '.join(f'''8{chr(39)}h{e['entry']:02x}''' for e in same)}: grant_of = {{1'b1, {fields[1:]};        // {same[0]['adapter']}")
    return "\n".join(out + [f"        default: grant_of = {WIDTH + 1}'d0;", "    endcase", "endfunction"]) + "\n"


def router_vh(table):
    kinds = {}
    for e in table:
        kinds.setdefault(tuple(sorted(e["table"].items())), []).append(e)
    out = [HEAD, f"localparam [7:0] POLICY = 8'h{digest(table):02x};", "// Is this byte what the entry's route has at this address? Off everywhere else. Address 23 holds the entry itself",
           "function route_ok(input [7:0] who, input [5:0] at, input [7:0] value);", "    reg [5:0] kind; reg [7:0] right;", "    begin", "        case (who)"]
    for i, same in enumerate(kinds.values(), 1):
        out.append(f"            {', '.join(f'''8{chr(39)}h{e['entry']:02x}''' for e in same)}: kind = 6'd{i};        // {' '.join(dict.fromkeys(e['program'] for e in same))}")
    out += ["            default: kind = 6'd0;", "        endcase", "        right = at == 6'd23 ? who : (at >= 6'd24 && at < 6'd40) ? 8'h1f : 8'h00;", "        case ({kind, at})"]
    assert len(kinds) < 64
    for i, settings in enumerate(kinds, 1):
        out += [f"            {{6'd{i}, 6'd{k}}}: right = 8'h{v:02x};" for k, v in settings]
    return "\n".join(out + ["            default: ;", "        endcase", "        route_ok = kind != 6'd0 && value == right;", "    end", "endfunction"]) + "\n"


def table_csv():
    table = {(e["program"], e["adapter"]): e for e in entries()}
    loose = {e["entry"] & ~LOOSE: e["entry"] for e in entries() if e["entry"] & LOOSE}
    f = io.StringIO()
    w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
    w.writeheader()
    for program, adapter, variant, words, why, route, _ in evidence():
        e = table.get((program, adapter)) if not why else None
        row = {"program": program, "adapter": adapter, "variant": variant, "words": words, "status": "available" if e else "unavailable", "reason": why, "route": route}
        if e:
            pd, usb = target_max(e, False), target_max(e, True)
            row |= {"entry": f"{e['entry']:02x}", "loose_entry": f"{loose[e['entry']]:02x}" if e["entry"] in loose else "", "fast_id": f"{e['fast']:02x}", "wide_id": f"{e['wide']:02x}", "modes": " ".join(e["modes"]),
                    "level_V": " ".join(f"{m} {a / 10}-{b / 10}" for m, (a, b) in e["modes"].items() if b), "supplies": " ".join(x for x in ("VCC_IO", "5V_SW") if x in e["supplies"]),
                    "adapter_VCC_IO_mA": e["load"][0], "adapter_5V_SW_mA": e["load"][1], "target_VCC_IO_mA": pd["VCC_IO"], "target_5V_SW_mA": pd["5V_SW"], "target_VCC_IO_usb_mA": usb["VCC_IO"],
                    "target_5V_SW_usb_mA": usb["5V_SW"]}
        w.writerow(row)
    return f.getvalue()


def files():
    return {"grants.csv": table_csv(), "gateware/grants.vh": guard_vh(entries()), "gateware/routes.vh": router_vh(entries())}


def main():
    bad = problems()
    for name, text in files().items():
        if "--check" not in sys.argv and not bad:
            (HERE / name).write_text(text, encoding="utf-8")
        elif not (HERE / name).is_file() or (HERE / name).read_text(encoding="utf-8") != text:
            bad.append(f"{name} is out of date")
    print("\n".join(bad) if bad else f"grant rules pass: {len(entries())} entries")
    return bool(bad)


if __name__ == "__main__":
    raise SystemExit(main())
