"""Fail on missing tests, simulator annotation errors or incorrect edge delays."""
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

# First buffer on the clock tree, in ps. Independent readings of INTERCONNECT
# clk -> clkbuf_regs_0_clk.A and IOPATH A -> X in the pinned files.
EXPECTED = {"slow": {"1": (231, 209), "0": (201, 203)},
            "fast": {"1": (116, 90), "0": (103, 89)}}


def check(path, corner, count):
    log = (path / "run.log").read_text()
    if re.search(r"SDF (?:ERROR|WARNING)|Unable to match|Unable to find", log, re.I):
        raise ValueError("check SDF diagnostics in run.log")
    cases = ElementTree.parse(path / "results.xml").findall(".//testcase")
    passed = [c.get("name") for c in cases if all(e.tag == "properties" for e in c)]
    if len(cases) != count or len(passed) != count or any(c.find("failure") is not None for c in cases):
        raise ValueError(f"expected {count} passes, got {passed}")
    edges = re.findall(r"^(PIN|WIRE|CELL) ([01]) (\d+)$", log, re.M)
    for level, expected in EXPECTED[corner].items():
        times = {kind: [int(t) for k, v, t in edges if k == kind and v == level]
                 for kind in ("PIN", "WIRE", "CELL")}
        pins = [t for t in times["PIN"] if t > 0]
        if len(pins) < 3:
            raise ValueError(f"missing clock edges {times}")
        wire, cell = expected
        for t in pins:
            if t + wire not in times["WIRE"] or t + wire + cell not in times["CELL"]:
                raise ValueError(f"expected {expected} ps at {t} ps, got {times}")
    print(corner, passed, "clock delays (wire, cell) ps", EXPECTED[corner])


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
