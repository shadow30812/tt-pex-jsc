"""Replay one continuous session on PEX, scaling 5000 clocks/tick to two."""
import argparse
import json
from pathlib import Path
from pexsim import Chip
from build import build
from check import CASES, check


def run(cases):
    frames = json.loads(Path(__file__).with_name('images.json').read_text())
    assert frames == build()
    c = Chip()
    blob = bytes.fromhex(frames[0])[2:]
    assert c.load(0, [int.from_bytes(blob[i:i+2], 'big') for i in range(0, len(blob), 2)])
    for f in frames[1:]:
        _, addr, hi, lo = bytes.fromhex(f)
        c.write_reg(addr, {0x40: 2, 0x4d: 280, 0x4f: 0}.get(addr, hi*256+lo))
    now, last = 0, 1
    edges = []

    def drive(level, us):
        nonlocal now, last
        for _ in range(us // 50):
            c.step(0xff if level else 0xd7, 0xfc | level << 1 | last)
            now += 50000
            current = 1 - (c.pins.uio_oe & 1)
            if current != last:
                edges.append([now, current])
                last = current

    drive(1, 30000)
    assert not edges
    for value, mode in cases:
        tx, edges = [], []
        word = value << 8 | (255-value)
        if mode == 'bad':
            word ^= 1
        for i in reversed(range(8 if mode == 'short' else 0, 16)):
            width = 1000 if word >> i & 1 else 4000
            tx.append([now, 0])
            drive(0, width)
            tx.append([now, 1])
            drive(1, 7000-width)
        drive(1, 65000)
        print(value, mode, check(dict(value=value, mode=mode, requests=tx,
                                      end=now, edges=edges, status=c.read_reg(3))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="test all 256 bytes with both faults")
    cases = [(i, mode) for i in range(256) for mode in ("bad", "short", "ok")] if parser.parse_args().all else CASES
    run(cases)
