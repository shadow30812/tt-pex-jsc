"""Adapt the pinned OpenSTA SDF and flat netlist to Icarus 13, in a scratch directory."""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def prepare(net, sdf, corner, out):
    require(corner in ("fast", "slow"), corner)
    require("(TIMESCALE 1ns)" in sdf and "(DIVIDER .)" in sdf, "unexpected SDF units")
    require("1.080" in sdf[:300] if corner == "slow" else "1.320" in sdf[:300], "wrong corner")
    out.mkdir(parents=True, exist_ok=True)
    instance = re.compile(r"^ (sg13cmos5l_\w+|RM_IHPSG13_\w+) (\S+) +\((.*?)\);", re.M | re.S)
    cells = list(instance.finditer(net))
    wires = {}
    names = {}
    conns = {}
    for m in cells:
        master, inst, body = m.groups()
        inst = inst.lstrip(chr(92))
        names[inst] = master
        conns[inst] = {}
        for pin, expr in re.findall(r"\.(\w+)\(([^)]+)\)", body):
            pins = [s.strip() for s in expr.strip("{}").split(",")]
            keys = [inst+"."+pin+(f"[{len(pins)-i-1}]" if len(pins)>1 else "") for i in range(len(pins))]
            conns[inst][pin] = keys
            wires.update(zip(keys, pins))
    require(len(names) == len(cells), "duplicate instance")
    original = wires.copy()
    extra = []
    def value(s):
        fields = s.split(":")
        require(len(fields) == 3, s)
        return round(1000*float(fields[0 if corner == "fast" else 2]))
    def delays(line):
        vals = [value(x) for x in re.findall(r"\(([\d.:]+)\)", line)]
        require(len(vals) in (1,2), line)
        return vals[0], vals[-1]
    def signal(s):
        return s + " " if s.startswith(chr(92)) else s
    def delay(pin, pair, is_output):
        a, b = pair
        if a == b == 0:
            return
        tmp = f"pex_sdf_{len(extra)}"
        old = signal(wires[pin])
        wires[pin] = tmp
        src, dst = (tmp, old) if is_output else (old, tmp)
        extra.append(f"wire {tmp}; assign #({a},{b}) {dst} = {src};")
    header, *blocks = sdf.rstrip().removesuffix(")").split("\n (CELL\n")
    top, *instances = blocks
    require("(INSTANCE)" in top, "missing top")
    seen = set()
    for line in top.splitlines():
        if "(INTERCONNECT " not in line:
            continue
        _, src, dst, *_ = line.replace(chr(92), "").split()
        require(dst not in seen and original.get(src, src) == original.get(dst, dst), (src, dst))
        seen.add(dst)
        delay(dst if dst in original else src, delays(line), dst not in original)
    require(len(seen) == sdf.count("(INTERCONNECT "), "wire count")
    wire_delays = len(extra)
    cell_sdf = [header]
    macros = set()
    counts = collections.Counter()
    timing = 0
    for block in instances:
        master, inst = re.search(r"\(CELLTYPE \"([^\"]+)\"\)\s+\(INSTANCE (\S+)\)", block).groups()
        inst = inst.replace(chr(92), "")
        require(names.pop(inst) == master, inst)
        delay_block, _, checks = block.partition("  (TIMINGCHECK")
        timing += bool(checks)
        if master.startswith("RM_IHP"):
            for line in delay_block.splitlines():
                if "(IOPATH " in line:
                    _, clock, pin, *_ = line.split()
                    key = inst+"."+pin
                    require(clock == "A_CLK" and pin.startswith("A_DOUT[") and key not in macros, line)
                    macros.add(key)
                    delay(key, delays(line), True)
        else:
            counts[master] += delay_block.count("(IOPATH ")
            cell_sdf.append(" (CELL\n" + delay_block.rstrip() + ("\n )" if checks else ""))
    # Physical-only cells and constant drivers have no input-to-output paths.
    require(set(names.values()) == {"sg13cmos5l_" + kind for kind in
            ("decap_8", "decap_4", "fill_1", "fill_2", "tiehi", "antennanp")}, "missing timing cell")
    require(len(macros)==32 and sum(counts.values())+32 == sdf.count("(IOPATH "), "cell count")
    def emit(m):
        master, inst, _ = m.groups()
        parts = []
        for pin, keys in conns[inst.lstrip(chr(92))].items():
            vals = [signal(wires[k]) for k in keys]
            parts.append(f".{pin}("+ (vals[0] if len(vals)==1 else "{"+",".join(vals)+"}") +")")
        return " "+master+" "+inst+" ("+", ".join(parts)+");"
    result = instance.sub(emit, net)
    result = result.replace(emit(cells[0]),"\n".join(extra)+"\n"+emit(cells[0]),1)
    (out/"routed.v").write_text("`timescale 1ps/1ps\n"+result)
    text = "\n".join(cell_sdf)
    text += "\n)"
    require(text.count("(")==text.count(")"), "unbalanced SDF")
    (out/"cells.sdf").write_text(text+"\n")
    stats = dict(corner=corner, interconnect=len(seen), nonzero_wires=wire_delays,
                 sram_outputs=len(macros), cell_arcs=sum(counts.values()), timingcheck_blocks_excluded=timing,
                 netlist_sha256=hashlib.sha256(net.encode()).hexdigest(),
                 sdf_sha256=hashlib.sha256(sdf.encode()).hexdigest())
    print(stats)
    (out/"coverage.json").write_text(json.dumps(stats,indent=2)+"\n")


if __name__ == "__main__":
    net, sdf, corner, out = sys.argv[1:]
    prepare(Path(net).read_text(),Path(sdf).read_text(),corner,Path(out))
