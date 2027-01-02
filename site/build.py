"""Assemble the public files. --live also resolves the existing Cloudflare D1 binding."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist"
PUBLIC = ("index.html", "style.css", "app.js", "owl.png", "404.html", "_headers", "robots.txt",
          "viewer.js", "assembly.bin")
THREE = ("three.core.min.js", "three.module.min.js", "LICENSE")
RENDERS = ("housing.png", "housing-exploded.png", "main-board-top.png", "icepi-adapter-top.png", "next-board-top.jpg", "next-board-plugged-in.jpg")


def build():
    # Never publish the repository, Worker, migrations, credentials or test fixtures.
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        dest = Path(tmp)
        for name in PUBLIC:
            shutil.copyfile(HERE / "public" / name, dest / name)
        for name in RENDERS:
            shutil.copyfile(HERE.parent / "docs" / "images" / name, dest / name)
        vendor = HERE / "vendor" / "three"
        hashes = {name: digest for digest, name in
                  (line.split() for line in (vendor / "SHA256SUMS").read_text().splitlines())}
        for name in THREE:
            asset = (vendor / name).read_bytes()
            if hashlib.sha256(asset).hexdigest() != hashes[name]:
                raise SystemExit(f"Three.js asset mismatch: {name}")
            (dest / name).write_bytes(asset)
        if DIST.exists():
            unexpected = {f.name for f in DIST.iterdir()} - set(PUBLIC + RENDERS + THREE)
            if unexpected:
                raise SystemExit(f"Unexpected files in dist: {sorted(unexpected)}")
            shutil.rmtree(DIST)
        dest.rename(DIST)


def live_config():
    # Read only. Provisioning, migrations and deployment are explicit operations.
    config = (HERE / "wrangler.toml").read_text()
    databases = subprocess.check_output(["wrangler", "d1", "list", "--json"], cwd=HERE, text=True)
    matches = [row for row in json.loads(databases) if row["name"] == "workbench-io-launch"]
    if len(matches) != 1:
        raise SystemExit("Expected one existing workbench-io-launch database in this account")
    ident = uuid.UUID(matches[0]["uuid"])
    (HERE / "wrangler.live.toml").write_text(config + f'database_id = "{ident}"\n')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    options = parser.parse_args()
    build()
    if options.live:
        live_config()
