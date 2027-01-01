"""Join pinned PEX slow-corner electrical warnings to post-route DEF nets."""
import argparse
import csv
import json
from pathlib import Path
import re


def routed_pins(layout):
    text = layout.read_text().split("\nNETS ", 1)[1].split("END NETS", 1)[0]
    index = {}
    for net in text.split("\n    - ")[1:]:
        name = net.split()[0]
        pins = re.findall(r"\( (\S+) (\S+) \)", net.split(" + ", 1)[0])
        diodes = sum(cell.startswith("ANTENNA_") for cell, _ in pins)
        for cell, port in pins:
            index[f"{cell}/{port}".replace("\\", "")] = name, diodes
    return index


def audit(root):
    corner, = root.glob("*-openroad-stapostpnr/nom_slow*")
    layout, = (root / "final/def").glob("*.def")
    index = routed_pins(layout)
    metrics = json.loads((root / "final/metrics.json").read_text())
    checks = (corner / "checks.rpt").read_text()
    rows = []
    for rule, metric in (("fanout", "fanout"), ("slew", "slew"), ("capacitance", "cap")):
        # OpenSTA omits a table with no violations. Require agreement
        # between the report footer and corner metrics before accepting it.
        expected = metrics[f"design__max_{metric}_violation__count__corner:{corner.name}"]
        _, marker, section = checks.partition(f"\nmax {rule}\n")
        if not marker:
            if expected == 0 and f"max {metric} violation count 0" in checks.splitlines():
                continue
            raise ValueError(f"Missing {rule} table")
        table = section.strip().split("\n\n")[0]
        start = len(rows)
        for line in table.splitlines():
            if "(VIOLATED)" not in line:
                continue
            pin, limit, actual, *_ = line.split()
            net, diodes = index[pin]
            clock = pin.startswith("clkbuf") or net.startswith("clknet")
            rows.append((rule, pin, net, limit, actual, diodes, clock))
        if len(rows) - start != expected:
            raise ValueError(f"Expected {expected} {rule} violations")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wokwi", type=Path, help="Extracted GDS_logs/runs/wokwi directory")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = audit(args.wokwi)
    with args.output.open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow("rule pin net limit actual antenna_loads clock_name".split())
        writer.writerows(rows)
    for rule in ("fanout", "slew", "capacitance"):
        subset = [row for row in rows if row[0] == rule]
        print(rule, len(subset), "pins on", len({row[2] for row in subset}), "nets")
    fanout = [row for row in rows if row[0] == "fanout"]
    print("Clock names", sum(row[-1] for row in fanout))
    print("Other nets within limit before counting antenna loads",
          sum(int(n) - diodes <= int(limit) for _, _, _, limit, n, diodes, clock
              in fanout if not clock and diodes))
