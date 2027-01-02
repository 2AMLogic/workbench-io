"""Route the placed boards with Freerouting and save the result as a Specctra session.

  FREEROUTING_JAR=/path/to/freerouting-2.6.0.jar python3 hardware/route_boards.py [--only=main-board]

Run this only after changing the placement, netlist or design rules, then run generate_boards.py, which reads the saved
session. Another machine or version may route differently, so the output is committed as hardware/<board>/<board>.ses.
Needs Java 25 or later and KiCad 10's Python module pcbnew.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from generate_boards import BOARDS, POWER_NETS, ROOT, SIZE, VT_STRIP, WIDTH, place_board

CRITICAL = ("XIN", "XOUT", "XTAL2", "RP_DP", "RP_DM", "USB_DP", "USB_DM")
# Keep priority on both sides of K1 and K2. UIO0 and UIO1 make long detours if they come later.
FAST = ("UIO0", "UIO1", "UIO2", "UIO3", "PCA_SCL", "PCA_SDA", "TW_UIO2", "TW_UIO3",
        "T_UIO2", "T_UIO3", "T_SCL", "T_SDA", "P_SCL", "P_SDA", "A_SCL", "A_SDA", "B_SCL", "B_SDA")
PIN_CLEARANCE = 290             # um: plated hole pad to track or via, the 0.28 mm custom rule plus 0.01 mm


def rules_for_router(dsn, name):
    """Add what KiCad's export leaves out: plane layers, the plated-hole rule and the widths of the supply tracks."""
    text = re.sub(r"(\(layer In\d+\.(?:GND|PWR)\s+\(type )signal", r"\1power", dsn)
    text, count = re.subn(r"\(clearance [\d.]+ \(type smd_smd\)\)",
                          lambda m: f"{m.group(0)}\n      (clearance {PIN_CLEARANCE} (type pin_wire))"
                                    f"\n      (clearance {PIN_CLEARANCE} (type pin_via))", text, count=1)
    if not count:
        raise SystemExit("the DSN has no smd_smd rule to extend")
    if name != "main-board":
        return text
    # The router keeps 0.15 mm from the outline; the design rule is 0.3 mm. Give it an outline 0.16 mm inside the real one.
    w, h = (round(v * 1000) for v in SIZE)
    text, count = re.subn(r"\(boundary\s+\(path pcb 0 [^)]*\)\s*\)",
                          f"(boundary (path pcb 0  160 -160  {w - 160} -160  {w - 160} -{h - 160}  160 -{h - 160}  160 -160))", text)
    if count != 1:
        raise SystemExit("expected one board outline")
    # The ground fill on the outer layers joins vias only. Leave it out, or the router counts every ground pad as connected.
    text, count = re.subn(r"\(plane GND \(polygon [FB]\.Cu 0[^)]*\)\)", "", text)
    if count != 2:
        raise SystemExit(f"expected ground fill on two outer layers, found {count}")
    # VT and +3V3 share the inner power layer. Give the router areas that do not overlap, 0.3 mm inside each zone.
    x0, y0, x1, y1 = (round(v * 1000) for v in VT_STRIP)
    m = 300
    vt = [(x0 + m, y0 + m), (x1 - m, y0 + m), (x1 - m, y1 - m), (x0 + m, y1 - m)]
    v33 = [(500, 500), (w - 500, 500), (w - 500, h - 500), (x1 + m, h - 500), (x1 + m, y0 - m), (x0 - m, y0 - m), (x0 - m, h - 500), (500, h - 500)]
    for net, points in (("VT", vt), ("+3V3", v33)):
        shape = " ".join(f"{x} -{y}" for x, y in points + points[:1])
        text, count = re.subn(rf"\(plane {re.escape(net)} \(polygon (\S+) 0[^)]*\)\)",
                              lambda m: f"(plane {net} (polygon {m.group(1)} 0 {shape}))", text)
        if count != 1:
            raise SystemExit(f"expected one {net} plane, found {count}")
    via = re.search(r'\(via "([^"]+)"', text).group(1)
    power = re.search(r"    \(class Power ([^(]*)\(circuit.*?\n    \)\n", text, re.S)
    if not power:
        raise SystemExit("the DSN has no Power class: KiCad did not read the project file")
    by_width = {}
    for net in power.group(1).split():
        by_width.setdefault(WIDTH.get(net, 0.3), []).append(net)
    classes = "".join(f'    (class Power{round(w * 1000)} {" ".join(nets)}\n      (circuit (use_via "{via}"))\n'
                      f"      (rule (width {round(w * 1000)}) (clearance 150))\n    )\n" for w, nets in sorted(by_width.items()))
    text = text.replace(power.group(0), classes)
    # The crystal, core supply and USB pairs go first, so the rest of the board makes way for them.
    for net in CRITICAL + FAST:
        text, count = re.subn(rf"(\(class kicad_default [^(]*?)\s{re.escape(net)}(?=\s)", r"\1", text, count=1)
        if count != 1:
            raise SystemExit(f"{net} is not in the default net class")
    first = "".join(f'    (class {name} {" ".join(nets)}\n      (circuit (use_via "{via}"))\n      (rule (width 150) (clearance 150))\n    )\n'
                    for name, nets in (("Critical", CRITICAL), ("Fast", FAST)))
    return text.replace("    (class kicad_default", first + "    (class kicad_default", 1)


# Found by trying: the main board needs its supply and critical nets first, and optimizing it takes long for little gain.
# Optimizing the adapter leaves more of its ground fill whole. Check any new result with generate_boards.py.
OPTIONS = {
    "main-board": ["--router.optimizer.enabled=false", "--router.autorouter.priority_net_classes=Critical,Power300,Fast",
                   "--router.autorouter.item_order_seed=0"],
    "icepi-adapter": ["--router.optimizer.enabled=true"],
}


def route(name, dsn, jar, passes):
    """Run Freerouting on one board. Refuse a result with open connections."""
    log, ses = dsn.with_suffix(".log"), dsn.with_suffix(".ses")
    with open(log, "w", encoding="utf-8") as out:
        subprocess.run(["java", "-Djava.awt.headless=true", "-jar", jar, "--gui.enabled=false",
                        "--usage_and_diagnostic_data.disable_analytics=true", "--router.fanout.enabled=true",
                        "--router.automatic_neckdown=true", "--router.neck_width_um=150",
                        "--router.autorouter.via_in_pad=false", "--router.autorouter.via_touching_pad=false",
                        f"--router.autorouter.max_passes={passes}", *OPTIONS[name], "-de", dsn.name, "-do", ses.name],
                       cwd=dsn.parent, stdout=out, stderr=subprocess.STDOUT, check=True)
    text = log.read_text(encoding="utf-8")
    done = re.findall(r"final score: \S+ \((\d+) unrouted and (\d+) violations\)", text)
    if not done or not ses.is_file():
        raise SystemExit(f"{name}: Freerouting gave no result; log:\n{text[-2000:]}")
    # It counts the vias in the controller's thermal pad as violations. They are there before routing starts.
    before = re.search(r"Board has (\d+) pre-existing clearance violation", text)
    unrouted, added = int(done[-1][0]), int(done[-1][1]) - (int(before.group(1)) if before else 0)
    print(f"{name}: {unrouted} unrouted, {added} violations added", flush=True)
    return ses if unrouted == 0 and added <= 0 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=BOARDS)
    parser.add_argument("--passes", type=int, default=60)
    args = parser.parse_args()
    jar = os.environ.get("FREEROUTING_JAR")
    if not jar or not Path(jar).is_file():
        raise SystemExit("set FREEROUTING_JAR to the Freerouting 2.6.0 jar (https://github.com/freerouting/freerouting/releases)")
    jar = str(Path(jar).resolve())
    names = [args.only] if args.only else list(BOARDS)
    with tempfile.TemporaryDirectory() as scratch:
        inputs = {}
        for name in names:                                    # pcbnew is not thread safe, so export one at a time
            board_dir = Path(scratch) / name
            board_dir.mkdir()
            board, rules = place_board(name, board_dir)
            pcb = board_dir / f"{name}.kicad_pcb"
            board.save(str(pcb))
            pcb.with_suffix(".kicad_pro").write_text(rules.project(name, POWER_NETS), encoding="utf-8")   # holds the net classes
            dsn = board_dir / f"{name}.dsn"
            # In a new process: this one keeps the project settings it had before the file above was written.
            subprocess.run([sys.executable, "-c", "import pcbnew, sys; "
                            "sys.exit(not pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(sys.argv[1]), sys.argv[2]))", pcb, dsn], check=True)
            text = rules_for_router(dsn.read_text(encoding="utf-8"), name)
            dsn.write_text(re.sub(r'^\(pcb "[^"]*"', f'(pcb "{name}.dsn"', text), encoding="utf-8")
            inputs[name] = dsn
        with ThreadPoolExecutor() as pool:
            results = dict(zip(names, pool.map(lambda n: route(n, inputs[n], jar, args.passes), names)))
        for name, ses in results.items():
            if ses:
                shutil.copyfile(ses, ROOT / "hardware" / name / f"{name}.ses")
                print(f"Wrote hardware/{name}/{name}.ses")
    return int(any(ses is None for ses in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
