"""Write the fabrication files, the bill of materials and renders of both boards from the committed board files.

  export_fab.py           write the files
  export_fab.py --check   fail if a committed file is out of date

Needs kicad-cli 10. The commands are in docs/layout.md; this script runs them so nothing is done by hand.
"""
import os, re, subprocess, sys, tempfile, filecmp

HERE = os.path.dirname(os.path.abspath(__file__))
BOARDS = ("main-board", "icepi-adapter")
COPPER = {"main-board": "F.Cu,In1.GND,In2.PWR,B.Cu", "icepi-adapter": "F.Cu,B.Cu"}
OTHER = "F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def run(*cmd):
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def write(root):
    """Write everything under root (the hardware directory's parent). Returns the files written, relative to it."""
    files = []
    for name in BOARDS:
        pcb, sch = f"{root}/hardware/{name}/{name}.kicad_pcb", f"{root}/hardware/{name}/{name}.kicad_sch"
        fab = f"{root}/hardware/{name}/fab"
        os.makedirs(fab, exist_ok=True)
        os.makedirs(f"{root}/docs/images", exist_ok=True)
        run("kicad-cli", "pcb", "export", "gerbers", "--output", fab + "/", "--layers", f"{COPPER[name]},{OTHER}", "--no-x2",
            "--disable-aperture-macros", "--subtract-soldermask", pcb)
        run("kicad-cli", "pcb", "export", "drill", "--output", fab + "/", "--format", "excellon", "--drill-origin", "absolute",
            "--excellon-units", "mm", "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", pcb)
        run("kicad-cli", "pcb", "export", "pos", "--output", f"{fab}/{name}-positions.csv", "--format", "csv", "--units", "mm",
            "--side", "both", pcb)
        run("kicad-cli", "sch", "export", "bom", "--output", f"{root}/hardware/{name}/bom.csv", "--fields",
            "Reference,Value,Footprint,QUANTITY,DNP", "--labels", "Refs,Value,Footprint,Qty,DNP", "--group-by", "Value,Footprint", sch)
        files += sorted(f"hardware/{name}/fab/{f}" for f in os.listdir(fab)) + [f"hardware/{name}/bom.csv"]
        for side in ("top", "bottom"):
            png = f"docs/images/{name}-{side}.png"
            run("kicad-cli", "pcb", "render", "--output", f"{root}/{png}", "--side", side, "--quality", "high", "--width", "2000",
                "--height", "1400", "--zoom", "1.0", "--background", "opaque", pcb)
            files.append(png)
    return files


def same(a, b):
    """Equal, ignoring the dates kicad-cli prints in Gerber and Excellon headers."""
    if filecmp.cmp(a, b, shallow=False):
        return True
    strip = lambda p: re.sub(r"^.*(date|Date).*$", "", open(p, encoding="utf-8", errors="ignore").read(), flags=re.M)
    return strip(a) == strip(b)


if __name__ == "__main__":
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as t:
            old = [f for f in write(t) if not f.endswith(".png")        # renders are not compared pixel by pixel
                   and (not os.path.exists(f"{HERE}/../{f}") or not same(f"{t}/{f}", f"{HERE}/../{f}"))]
        print("Out of date: " + ", ".join(old) if old else "All fabrication files are up to date.")
        sys.exit(1 if old else 0)
    print("Wrote " + ", ".join(write(os.path.dirname(HERE))))
