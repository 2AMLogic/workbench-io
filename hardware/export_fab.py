"""Export Gerbers, drills, placement files, bills of materials and renders using kicad-cli 10.

  export_fab.py           write the files
  export_fab.py --check   verify the committed BOMs and fabrication checksums

The eight adapters of the next board get Gerbers, drills and placement files only.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
COPPER = {"main-board": "F.Cu,In1.GND,In2.PWR,B.Cu", "icepi-adapter": "F.Cu,B.Cu"}
ADAPTERS = ("breakout", "rs232", "rs485", "can", "onewire", "pmod", "qwiic", "arm")
OTHER = "F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
MANIFEST = Path("hardware/fab-checksums.json")
RENDER_SIZE = (2000, 1400)
CHECK_RENDER_SIZE = (200, 140)
GERBER_METADATA = re.compile(rb"^(?:G04 #@! |%|; #@! )TF\.(?:GenerationSoftware|CreationDate),"
                             rb"|^G04 Created by KiCad |^; DRILL file KiCad ")


def run(*cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def fabrication_content(path):
    """Keep fabrication data and ignore only KiCad's exporter version and timestamp."""
    if path.suffix == ".csv":
        return path.read_bytes()
    if path.suffix == ".gbrjob":
        job = json.loads(path.read_text(encoding="utf-8"))
        job["Header"].pop("CreationDate", None)
        job["Header"]["GenerationSoftware"].pop("Version", None)
        return json.dumps(job, sort_keys=True).encode()
    return b"\n".join(line for line in path.read_bytes().splitlines() if not GERBER_METADATA.match(line))


def write_fab(source, out, board, name, copper):
    """Export one board's fabrication files. Return their paths under out."""
    pcb = source / board / f"{name}.kicad_pcb"
    fab = out / board / "fab"
    fab.mkdir(parents=True, exist_ok=True)
    run("kicad-cli", "pcb", "export", "gerbers", "--output", f"{fab}/", "--layers", f"{copper},{OTHER}", "--no-x2",
        "--disable-aperture-macros", "--subtract-soldermask", pcb)
    run("kicad-cli", "pcb", "export", "drill", "--output", f"{fab}/", "--format", "excellon", "--drill-origin", "absolute",
        "--excellon-units", "mm", "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", pcb)
    run("kicad-cli", "pcb", "export", "pos", "--output", fab / f"{name}-positions.csv", "--format", "csv", "--units", "mm",
        "--side", "both", pcb)
    return [artifact.relative_to(out) for artifact in sorted(fab.iterdir())]


def write(source, out, render_size=RENDER_SIZE):
    """Read the PCB and schematics under source and write the exports under out."""
    files, fab = [], []
    width, height = map(str, render_size)
    (out / "docs/images").mkdir(parents=True, exist_ok=True)
    for name, copper in COPPER.items():
        board = Path("hardware") / name
        pcb = source / board / f"{name}.kicad_pcb"
        sch = source / board / f"{name}.kicad_sch"
        fab += write_fab(source, out, board, name, copper)
        bom = board / "bom.csv"
        run("kicad-cli", "sch", "export", "bom", "--output", out / bom, "--fields",
            "Reference,Value,Tolerance,Footprint,MPN,QUANTITY,DNP",
            "--labels", "Refs,Value,Tolerance,Footprint,MPN,Qty,DNP", "--group-by", "Value,Tolerance,Footprint,MPN,DNP", sch)
        files.append(bom)
        for side in ("top", "bottom"):
            png = Path("docs/images") / f"{name}-{side}.png"
            run("kicad-cli", "pcb", "render", "--output", out / png, "--side", side, "--quality", "high", "--width", width,
                "--height", height, "--zoom", "1.0", "--background", "opaque", pcb)
            files.append(png)
    for name in ADAPTERS:
        fab += write_fab(source, out, Path("hardware/next-board/adapters") / name, name, "F.Cu,B.Cu")
    checksums = {f.as_posix(): hashlib.sha256(fabrication_content(out / f)).hexdigest() for f in fab}
    (out / MANIFEST).write_text(json.dumps(checksums, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return fab + files + [MANIFEST]


def missing_mpns(bom):
    """KiCad omits parts excluded from the BOM and marks unpopulated rows DNP."""
    with bom.open(encoding="utf-8", newline="") as f:
        return {row["Refs"] for row in csv.DictReader(f)
                if row.get("DNP") != "DNP" and not (row.get("MPN") or "").strip()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch)
        files = write(ROOT, out, render_size=CHECK_RENDER_SIZE if args.check else RENDER_SIZE)
        if args.check:
            stale, missing = [], []
            for f in files:
                if f.parent.name == "fab":
                    continue
                committed = ROOT / f
                generated = out / f
                if not committed.is_file() or (f.suffix != ".png" and committed.read_bytes() != generated.read_bytes()):
                    stale.append(str(f))
                if f.name == "bom.csv":
                    refs = missing_mpns(generated)
                    if committed.is_file():
                        refs.update(missing_mpns(committed))
                    missing.extend(f"{f.parent.name}: {ref}" for ref in sorted(refs))
            if stale:
                print("Out of date: " + ", ".join(stale))
            if missing:
                print("Missing MPN: " + ", ".join(missing))
            if stale or missing:
                return 1
            print("All fabrication checksums and BOMs are up to date.")
            return 0
        for f in files:
            (ROOT / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(out / f, ROOT / f)
        print("Wrote " + ", ".join(map(str, files)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
