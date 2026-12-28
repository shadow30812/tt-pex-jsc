"""Offline Pi witness decoder, independent of RTL, model, assembler and UART return."""
import json
import sys
from pathlib import Path


def decode(row):
    changes = row['changes']
    assert changes[0] == [0, 0, 0] and changes[-1][1:] == [0, 0]
    assert row['window_ns'] >= 65000000
    # Half cycles last 500 us. Flag any gap large enough to hide one.
    assert row['max_gap_ns'] < 500000, row['max_gap_ns']
    edges = []
    for (t, old, _), (u, new, bit) in zip(changes, changes[1:]):
        assert t < u and new in (0, 1) and bit in (0, 1)
        if old != new:
            edges.append((u, new, bit))
    if row['request'] != 0x9f:
        assert not edges and not row['uart'] and len(changes) == 1
        return None
    assert len(edges) == 64, len(edges)
    word = 0
    for index, (t, clk, bit) in enumerate(edges):
        assert clk == 1-index%2
        if clk:
            word = (word << 1) | bit
    assert word >> 24 == 0x9f, hex(word)
    identity = f'{word & 0xffffff:06x}'
    assert identity == row['uart'], (identity, row['uart'])
    assert identity == '010219', f'Unexpected flash ID {identity}. Check the fitted part.'
    return identity


def check(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    assert [r['request'] for r in rows] == [159, 0, 159, 255, 159]
    ids = [decode(row) for row in rows]
    assert ids[0] == ids[2] == ids[4] and ids[0]
    print('Three matching SPI and UART IDs:', ids[0], 'and two silent rejections')


if __name__ == '__main__':
    check(sys.argv[1])
