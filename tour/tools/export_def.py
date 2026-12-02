"""DEF + STA report -> tour/data/path.json, pins.json, netlist.bin (the timing, pin and
netlist views).

  python tour/tools/export_def.py <final .def> <slow corner max.rpt> tour/data

path.json: the slowest register-to-register path at the slow corner, in order:
  {slack, arrival, required, stages: [{inst, cell, x, y, t}]} (um, ns; clock tree left out).
pins.json: [{name, dir, x, y}] for the signal pins (um).
netlist.bin: Uint16 [x0, y0, x1, y1] segments from each net's driver to its loads (um / q,
  q as in layers.json), for a sample of NET_CAP nets of 2-12 pins; the counts go to netlist.json.
"""
import json
import os
import random
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from export_regions import SKIP, parse  # noqa: E402

DBU = 1000
NET_CAP = 3000
OUT_PINS = {"X", "Y", "Q", "Q_N", "A_DOUT", "Z"}


def pins_of(path):
    out, cur = [], None
    with open(path) as fh:
        inside = False
        for line in fh:
            if line.startswith("PINS"):
                inside = True
                continue
            if line.startswith("END PINS"):
                break
            if not inside:
                continue
            m = re.match(r"\s*- (\S+) \+ NET \S+ (\+ SPECIAL )?\+ DIRECTION (\S+) \+ USE (\S+)", line)
            if m:
                cur = None if m[2] or m[4] != "SIGNAL" else {"name": m[1], "dir": m[3].lower()}
                continue
            m = re.search(r"PLACED \( (-?\d+) (-?\d+) \)", line)
            if m and cur:
                cur.update(x=int(m[1]) / DBU, y=int(m[2]) / DBU)
                out.append(cur)
                cur = None
    return out


def critical_path(rpt):
    """The first path in an OpenSTA max report: data stages after the clock reaches the
    startpoint, as (inst, cell, arrival)."""
    text = open(rpt).read()
    first = text.split("Startpoint:")[1]
    start = re.match(r"\s*(\S+)", first)[1]
    stages, seen, on = [], set(), False
    for line in first.splitlines():
        m = re.search(r"([\d.]+) [\^v] (\S+)/(\S+) \((\S+)\)", line)
        if m:
            inst = m[2]
            if inst == start:
                on = True
            if on and inst not in seen:
                seen.add(inst)
                stages.append((inst, m[4], float(m[1])))
        if "data arrival time" in line:
            break
    arrival = float(re.search(r"([\d.]+)\s+data arrival time", first)[1])
    required = float(re.search(r"([\d.]+)\s+data required time", first)[1])
    slack = float(re.search(r"(-?[\d.]+)\s+slack", first)[1])
    return stages, arrival, required, slack


def main(def_path, rpt, out):
    comps, nets = parse(def_path)
    comps = {k.replace("\\", ""): v for k, v in comps.items()}
    stages, arrival, required, slack = critical_path(rpt)
    # instance origin is the lower-left corner; the centre is close enough at die scale
    path = [{"inst": i, "cell": c, "x": comps[i][1] / DBU + 1, "y": comps[i][2] / DBU + 2,
             "t": t} for i, c, t in stages if i in comps]
    json.dump({"slack": slack, "arrival": arrival, "required": required, "stages": path},
              open(os.path.join(out, "path.json"), "w"), indent=0)
    print(f"path: {len(path)} stages, arrival {arrival} ns, slack {slack} ns, "
          f"{path[0]['inst']} -> {path[-1]['inst']}")

    pins = pins_of(def_path)
    json.dump(pins, open(os.path.join(out, "pins.json"), "w"), indent=0)
    print(f"pins: {len(pins)}")

    meta = json.load(open(os.path.join(out, "layers.json")))
    q = meta["q"]
    pos = {n: (x / DBU + 1, y / DBU + 2) for n, (c, x, y) in comps.items() if not SKIP.search(c)}
    usable = []
    for name, pl in nets:
        cells = [(i, p) for i, p in pl if i in pos]
        if not 2 <= len(cells) <= 12:
            continue
        drv = next((i for i, p in cells if p.split("[")[0] in OUT_PINS), None)
        if drv:
            usable.append((drv, [i for i, _ in cells if i != drv]))
    random.Random(1).shuffle(usable)
    segs = []
    for drv, loads in usable[:NET_CAP]:
        for ld in loads:
            segs.append((*pos[drv], *pos[ld]))
    a = np.clip(np.round(np.array(segs) / q), 0, 65535).astype("<u2")
    a.tofile(os.path.join(out, "netlist.bin"))
    json.dump({"nets": len(nets), "drawn": min(NET_CAP, len(usable)), "segments": len(segs),
               "cells": len(pos)}, open(os.path.join(out, "netlist.json"), "w"))
    print(f"netlist: {len(nets)} nets, {min(NET_CAP, len(usable))} drawn, {len(segs)} segments")


if __name__ == "__main__":
    main(*sys.argv[1:4])
