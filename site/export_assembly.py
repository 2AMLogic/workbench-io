"""Export a compact mesh for the interactive exploded view from the housing CAD.

From site/ with KiCad 10 and its 3D library installed:
uv run --no-project --python 3.12 --with cadquery==2.6.1 python -B export_assembly.py
"""
from collections import defaultdict
import gzip
from pathlib import Path
import struct
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from hardware.housing import housing as cad  # noqa: E402


def meshes():
    at = cad.positions()
    parts = (cad.base(at), cad.board_model(), cad.daughterboard(at), cad.lid(at), cad.cover())
    groups = defaultdict(list)
    for layer, part in enumerate(parts):
        for solid in part.solids().vals():
            # The housing model uses a simple clearance envelope for the daughterboard.
            # Keep the board substrate, package bodies and small contacts separate.
            bounds = solid.BoundingBox()
            material = layer
            if layer == 1 and bounds.xlen < 100:
                material = 6 if min(bounds.xlen, bounds.ylen) < 0.65 or bounds.zmin < -1.65 else 5
            vertices, faces = solid.tessellate(0.045, 0.32)
            if faces:
                points = np.array([v.toTuple() for v in vertices])
                groups[layer, material].append(points[np.asarray(faces)])
    for (layer, material), triangles in sorted(groups.items()):
        points = np.concatenate(triangles).reshape(-1, 3)
        points -= [cad.W / 2, -cad.H / 2, 0]
        packed = np.rint(points * 200)
        if abs(packed).max() > 32767:
            raise ValueError("Position outside mesh range")
        vertices, indices = np.unique(packed.astype("<i2"), axis=0, return_inverse=True)
        indices = indices.reshape(-1, 3)
        # Omit collapsed edges after rounding coordinates to the nearest 5 micrometres.
        indices = indices[np.all(indices != np.roll(indices, 1, axis=1), axis=1)]
        index_type = "<u2" if len(vertices) < 65536 else "<u4"
        print(f"Layer {layer}, material {material}: {len(vertices)} vertices, {len(indices)} faces")
        yield (struct.pack("<BBII", layer, material, len(vertices), indices.size)
               + vertices.tobytes() + indices.astype(index_type).tobytes())


if __name__ == "__main__":
    data = gzip.compress(b"WIO1" + b"".join(meshes()), compresslevel=9, mtime=0)
    dest = HERE / "public/assembly.bin"
    dest.write_bytes(data)
    print(f"{len(data):,} bytes written to {dest.name}")
