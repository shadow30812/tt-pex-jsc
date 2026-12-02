"""DEF -> tour/data/cell_module.bin + regions.json: which block of PEX each standard cell is in.

  python tour/tools/export_regions.py <final .def> tour/data

Instance names are flattened by synthesis, but most flip-flop output nets keep their RTL
hierarchy (g_eng[1].u_eng.g_codec.x[3]). Each flop takes the module of its Q net; every other
cell takes the module of the nearest labelled cell through the netlist (breadth-first, skipping
nets with more than FANOUT_MAX pins such as clock and reset). SRAM macros are named directly.

cell_module.bin is one Uint8 per box of cells.bin (same order; 255 = filler or unlabelled).
Cells are matched by their lower-left corner (see the shift below).
"""
import collections
import json
import os
import re
import sys

import numpy as np
from scipy.spatial import cKDTree

FANOUT_MAX = 24
# (id, label, colour, net/instance prefix); first match wins, so sub-blocks before their engine
MODULES = [
    ("sram0", "Engine 0 program SRAM", "#7a5fb0", "g_eng[0].u_eng.u_imem"),
    ("sram1", "Engine 1 program SRAM", "#9a7fd0", "g_eng[1].u_eng.u_imem"),
    ("crc", "CRC unit", "#d4a017", "g_eng[0].u_eng.g_crc"),
    ("codec", "Line codec", "#2a9d8f", "g_eng[1].u_eng.g_codec"),
    ("tx0", "Engine 0 TX FIFO", "#e07a5f", "g_eng[0].u_eng.u_tx"),
    ("rx0", "Engine 0 RX FIFO", "#f2a65a", "g_eng[0].u_eng.u_rx"),
    ("tx1", "Engine 1 TX FIFO", "#e07a5f", "g_eng[1].u_eng.u_tx"),
    ("rx1", "Engine 1 RX FIFO", "#f2a65a", "g_eng[1].u_eng.u_rx"),
    ("div0", "Engine 0 bit-rate divider", "#81b29a", "g_eng[0].u_eng.u_div"),
    ("div1", "Engine 1 bit-rate divider", "#81b29a", "g_eng[1].u_eng.u_div"),
    ("eng0", "Engine 0 core", "#3d5a80", "g_eng[0].u_eng"),
    ("eng1", "Engine 1 core", "#5b7fb0", "g_eng[1].u_eng"),
    ("pins", "Pin matrix", "#c0577a", "u_pins"),
    ("spi", "Host SPI link", "#98c1d9", "u_spi"),
    ("rst", "Reset", "#888888", "u_rst"),
]
CTRL_PINS = {"CLK", "RESET_B", "SET_B", "GATE", "GATE_N"}
# The pin matrix drives and reads every engine; left unchecked its label floods into them.
MAX_LEVELS = {"pins": 3, "spi": 4}
SKIP = re.compile(r"fill|decap|tap|antenna|tiehi|tielo")


def module_of(name):
    name = name.replace("\\", "")
    for k, (_, _, _, pre) in enumerate(MODULES):
        if name.startswith(pre + ".") or name == pre:
            return k
    return None


def parse(path):
    comps, nets, sec, buf = {}, [], None, ""
    rx = re.compile(r"^\s*- (\S+) (\S+) .*?\( (-?\d+) (-?\d+) \)")
    with open(path) as fh:
        for line in fh:
            if line.startswith("COMPONENTS"):
                sec = "C"
                continue
            if line.startswith("NETS"):
                sec = "N"
                continue
            if line.startswith("END "):
                sec = None
                continue
            if sec == "C":
                m = rx.match(line)
                if m:
                    comps[m[1]] = (m[2], int(m[3]), int(m[4]))
            elif sec == "N":
                buf += line
                if line.rstrip().endswith(";"):
                    head = buf.split(None, 2)
                    pins = re.findall(r"\( (\S+) (\S+) \)", buf)
                    nets.append((head[1], pins))
                    buf = ""
    return comps, nets


def main(defpath, outdir):
    meta = json.load(open(os.path.join(outdir, "layers.json")))
    q, die = meta["q"], meta["die"]
    comps, nets = parse(defpath)
    print(f"{len(comps)} components, {len(nets)} nets")
    label = {}
    for name, (cell, _, _) in comps.items():
        if cell.startswith("RM_"):
            label[name] = module_of(name)
    adj = collections.defaultdict(list)
    for net, pins in nets:
        m = module_of(net)
        insts = [i for i, p in pins if i != "PIN"]
        if m is not None:
            for i, p in pins:
                if p == "Q" and i not in label:
                    label[i] = m
        # clock leaves and reset buffers tie flops of different blocks together: skip them
        if len(insts) <= FANOUT_MAX and not any(p in CTRL_PINS for _, p in pins):
            for i in insts:
                adj[i].append(insts)
    seeds = len(label)
    # Level by level; a cell reached from several modules in the same level takes the majority.
    # The macros are labelled but do not spread (their pins touch every block that reads them).
    frontier = [i for i in label if not comps[i][0].startswith("RM_")]
    level = 0
    while frontier:
        level += 1
        votes = collections.defaultdict(collections.Counter)
        for i in frontier:
            if MAX_LEVELS.get(MODULES[label[i]][0], 99) < level:
                continue
            for group in adj[i]:
                for j in group:
                    if j not in label and not SKIP.search(comps.get(j, ("",))[0]):
                        votes[j][label[i]] += 1
        for j, v in votes.items():
            label[j] = v.most_common(1)[0][0]
        frontier = list(votes)
        print(f"  level {level}: {len(votes)} cells")
    print(f"{seeds} cells labelled from net names, {len(label)} after the flood")

    cells = np.fromfile(os.path.join(outdir, meta["cells"]["file"]), dtype="<u2").reshape(-1, 5)
    # A cell's GDS box sticks out of its DEF placement box (by about 0.24 um left and 0.22 or
    # 0.39 um down, by orientation), so match by nearest placement origin after that shift.
    names = list(comps)
    origin = np.array([(comps[n][1] / 1000, comps[n][2] / 1000) for n in names])
    d, idx = cKDTree(origin).query(cells[:, :2] * q + [0.24, 0.30])
    out = np.full(len(cells), 255, dtype=np.uint8)
    ok = (d < 0.2) | ((cells[:, 4] == 4) & (d < 10))   # macros: their GDS has a halo
    for k in np.nonzero(ok)[0]:
        m = label.get(names[idx[k]])
        if m is not None:
            out[k] = m
    print(f"matched {ok.sum()} of {len(cells)} cells.bin boxes to DEF components "
          f"(median distance {np.median(d):.3f} um)")
    out.tofile(os.path.join(outdir, "cell_module.bin"))

    regions = []
    for k, (mid, lab, col, _) in enumerate(MODULES):
        sel = cells[out == k][:, :4].astype(float) * q
        if not len(sel):
            continue
        cx, cy = (sel[:, 0] + sel[:, 2]) / 2, (sel[:, 1] + sel[:, 3]) / 2
        lo_x, hi_x = np.percentile(cx, [3, 97])
        lo_y, hi_y = np.percentile(cy, [3, 97])
        if len(sel) < 40:                      # tiny blocks: the full extent
            lo_x, hi_x, lo_y, hi_y = sel[:, 0].min(), sel[:, 2].max(), sel[:, 1].min(), sel[:, 3].max()
        area = float(((sel[:, 2] - sel[:, 0]) * (sel[:, 3] - sel[:, 1])).sum())
        regions.append({"id": mid, "index": k, "label": lab, "color": col, "cells": int(len(sel)),
                        "area_um2": round(area), "rect": [round(v, 1) for v in (lo_x, lo_y, hi_x, hi_y)],
                        "centre": [round(float(np.median(cx)), 1), round(float(np.median(cy)), 1)]})
        print(f"  {mid:6s} {len(sel):6d} cells {area:9.0f} um2  centre "
              f"({np.median(cx):6.0f}, {np.median(cy):5.0f})")
    json.dump({"die": die, "modules": regions}, open(os.path.join(outdir, "regions.json"), "w"),
              indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
