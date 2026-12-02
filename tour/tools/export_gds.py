"""GDS -> tour/data: per-layer Float32 rectangles for the die tour.

  python tour/tools/export_gds.py --inspect build/sub/tt_um_shadow30812_pex.gds
  python tour/tools/export_gds.py build/sub/tt_um_shadow30812_pex.gds tour/data
"""
import collections
import json
import os
import sys

import gdstk
import numpy as np


def inspect(path):
    lib = gdstk.read_gds(path)
    top = lib.top_level()[0]
    (x0, y0), (x1, y1) = top.bounding_box()
    print(f"top cell {top.name}, die {x1 - x0:.2f} x {y1 - y0:.2f} um at ({x0:.2f}, {y0:.2f})")
    print(f"{len(lib.cells)} cells, {len(top.references)} references in the top cell")
    uses = collections.Counter(r.cell.name for r in top.references)
    for name, n in uses.most_common(25):
        print(f"  {n:6d}  {name}")
    per = collections.Counter()
    verts = collections.Counter()
    for p in top.get_polygons(include_paths=True):
        per[p.layer, p.datatype] += 1
        verts[p.layer, p.datatype] += len(p.points)
    print("layer/datatype  polygons  vertices (flattened)")
    for k in sorted(per):
        print(f"  {k[0]:3d}/{k[1]:<3d} {per[k]:9d} {verts[k]:9d}")


# IHP SG13 layer numbers (drawing datatype 0); the 5L stack stops at Metal4.
LAYERS = [  # name, (layer, datatype), colour, z (um, exaggerated), thickness
    ("Metal1", (8, 0), "#6f8fb3", 1.0, 0.5),
    ("Metal2", (10, 0), "#4fa38a", 2.0, 0.5),
    ("Metal3", (30, 0), "#c9a640", 3.0, 0.5),
    ("Metal4", (50, 0), "#d0703c", 4.0, 0.5),
]
BOUNDARY = (189, 4)          # prBoundary: one box per standard cell


def kind(name):
    """Colour class of a standard cell: 0 logic, 1 flip-flop, 2 buffer/delay, 3 filler/decap/tie,
    4 macro (SRAM or anything that is not a standard cell)."""
    if not name.startswith("sg13"):
        return 4
    n = name.split("_", 1)[1]
    if n.startswith(("dfr", "sdf", "dll", "dlh", "edf")):
        return 1
    if n.startswith(("buf", "dlygate", "clkbuf", "inv")):
        return 2
    if n.startswith(("fill", "decap", "tie", "antenna")):
        return 3
    return 0


def strips(pts):
    """A Manhattan polygon as rectangles: one horizontal strip between each pair of adjacent
    vertex y values, split where vertical edges cross it (even-odd rule)."""
    ys = np.unique(pts[:, 1])
    nxt = np.roll(pts, -1, axis=0)
    vert = pts[:, 0] == nxt[:, 0]
    ex = pts[vert, 0]
    elo = np.minimum(pts[vert, 1], nxt[vert, 1])
    ehi = np.maximum(pts[vert, 1], nxt[vert, 1])
    out, open_ = [], {}                       # (x0, x1) -> index of a strip that can grow up
    for y0, y1 in zip(ys[:-1], ys[1:]):
        ym = (y0 + y1) / 2
        xs = np.sort(ex[(elo < ym) & (ehi > ym)])
        now = {}
        for i in range(0, len(xs) - 1, 2):
            key = (xs[i], xs[i + 1])
            k = open_.get(key)
            if k is not None and out[k][3] == y0:  # same span right below: extend it
                out[k] = (out[k][0], out[k][1], out[k][2], y1)
            else:
                k = len(out)
                out.append((xs[i], y0, xs[i + 1], y1))
            now[key] = k
        open_ = now
    return out


def rects(polys):
    """Axis-aligned boxes. A rectangle (4 points, or more with collinear ones) is its bounding
    box; any other Manhattan polygon is cut into strips (strips()); a polygon with slanted
    edges falls back to its bounding box (the count is printed)."""
    out, cut, odd = [], 0, 0
    for p in polys:
        (x0, y0), (x1, y1) = p.bounding_box()
        if len(p.points) == 4 or (x1 - x0) * (y1 - y0) <= 1.001 * p.area():
            out.append((x0, y0, x1, y1))
            continue
        pts = p.points
        d = np.roll(pts, -1, axis=0) - pts
        if np.all((np.abs(d[:, 0]) < 1e-9) | (np.abs(d[:, 1]) < 1e-9)):
            out += strips(pts)
            cut += 1
        else:
            out.append((x0, y0, x1, y1))
            odd += 1
    return np.array(out, dtype=np.float64).reshape(-1, 4), cut, odd


TILE = (108.0, 89.0)         # um; the die is 16 x 8 tiles
TEX_W = 4096                 # texture width in pixels for the far views (0.42 um per pixel)


def texture(r, w, h, path):
    """Coverage of one layer as a greyscale PNG (white = metal), 2x supersampled. Far views draw
    this on one plane instead of hundreds of thousands of sub-pixel boxes."""
    from PIL import Image
    ss = 2
    sc = TEX_W * ss / w
    H = int(np.ceil(h * sc / ss)) * ss
    grid = np.zeros((H, TEX_W * ss), dtype=bool)
    px = np.floor(r * sc).astype(int)
    px[:, 2:] = np.maximum(px[:, 2:], px[:, :2] + 1)     # every box covers at least one pixel
    for x0, y0, x1, y1 in px:
        grid[y0:y1, x0:x1] = True
    cov = grid.reshape(H // ss, ss, TEX_W, ss).mean(axis=(1, 3))
    img = Image.fromarray((cov[::-1] * 255).astype(np.uint8), "L")   # PNG row 0 = top
    img.save(path, optimize=True)
    return os.path.getsize(path)


def export(path, outdir):
    os.makedirs(outdir, exist_ok=True)
    lib = gdstk.read_gds(path)
    top = lib.top_level()[0]
    (dx0, dy0), (dx1, dy1) = top.bounding_box()
    w, h = dx1 - dx0, dy1 - dy0
    q = max(w, h) / 65535                     # um per Uint16 step
    meta = {"die": [w, h], "q": q, "layers": [], "cells": None}
    total = 0

    def write(name, arr):
        nonlocal total
        a = np.round((arr - [dx0, dy0, dx0, dy0]) / q).clip(0, 65535).astype("<u2")
        a.tofile(os.path.join(outdir, name))
        total += a.nbytes
        return a.nbytes

    for name, (l, d), color, z, t in LAYERS:
        polys = top.get_polygons(layer=l, datatype=d)
        r, cut, odd = rects(polys)
        r = r[((r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])) >= MIN_AREA]
        # tiles: a box goes to the tile holding its centre; boxes bigger than half a tile go
        # to the "long" file, which close views always load
        cx = ((r[:, 0] + r[:, 2]) / 2 - dx0) // TILE[0]
        cy = ((r[:, 1] + r[:, 3]) / 2 - dy0) // TILE[1]
        long_ = ((r[:, 2] - r[:, 0]) > TILE[0] / 2) | ((r[:, 3] - r[:, 1]) > TILE[1] / 2)
        nb = write(f"layer_{name}_long.bin", r[long_])
        nt = int(np.ceil(w / TILE[0])), int(np.ceil(h / TILE[1]))
        for tx in range(nt[0]):
            for ty in range(nt[1]):
                sel = ~long_ & (cx == tx) & (cy == ty)
                nb += write(f"layer_{name}_{tx}_{ty}.bin", r[sel])
        meta["layers"].append({"name": name, "gds": [l, d], "file": f"layer_{name}_{{t}}.bin",
                               "tiles": list(nt), "tile_um": list(TILE), "color": color,
                               "z": z, "t": t, "n": len(r), "long": int(long_.sum())})
        tex = f"tex_{name}.png"
        tb = texture(r - [dx0, dy0, dx0, dy0], w, h, os.path.join(outdir, tex))
        meta["layers"][-1]["tex"] = tex
        print(f"{name:7s} {len(r):8d} boxes ({cut} cut into strips, {odd} slanted) {nb / 1e6:6.2f} MB, "
              f"texture {tb / 1e6:.2f} MB")

    cells = []
    for ref in top.references:
        bb = ref.bounding_box()
        if bb is None:
            continue
        k = kind(ref.cell.name)
        if ref.cell.name.startswith("VIA"):
            continue
        (x0, y0), (x1, y1) = bb
        cells.append((x0, y0, x1, y1, k))
    c = np.array(cells, dtype=np.float64)
    a = np.round((c[:, :4] - [dx0, dy0, dx0, dy0]) / q).clip(0, 65535).astype("<u2")
    a = np.concatenate([a, c[:, 4:].astype("<u2")], axis=1)
    a.tofile(os.path.join(outdir, "cells.bin"))
    total += a.nbytes
    meta["cells"] = {"file": "cells.bin", "n": len(a), "stride": 5,
                     "kinds": ["logic", "flip-flop", "buffer", "filler", "macro"]}
    print(f"cells   {len(a):8d} boxes {a.nbytes / 1e6:6.2f} MB "
          f"(by kind: {np.bincount(a[:, 4], minlength=5).tolist()})")
    with open(os.path.join(outdir, "layers.json"), "w") as fh:
        json.dump(meta, fh, indent=1)
    print(f"total {total / 1e6:.2f} MB in {outdir}")


MIN_AREA = 0.0               # um^2; raise it if the total is over budget


if __name__ == "__main__":
    if sys.argv[1] == "--inspect":
        inspect(sys.argv[2])
    else:
        export(sys.argv[1], sys.argv[2])
