"""Replay kernel edge events and the Pi input request log in monotonic ns."""
import json
import sys

# Each negative is followed by the corresponding valid frame.
CASES = [(0, 'ok'), (255, 'ok'), (0x96, 'bad'), (0x96, 'ok'),
         (0x39, 'short'), (0x39, 'ok'), (0x80, 'ok'), (1, 'ok'),
         (0xaa, 'ok'), (0x55, 'ok')]


# Eight further bytes from the SHA-256 of the frozen packet manifest.
CASES.extend((v, 'ok') for v in bytes.fromhex('29826dad0d9503ba'))


def decode(edges):
    assert [e[1] for e in edges] == [0, 1] * 10
    gaps = [(b[0] - a[0]) / 1e6 for a, b in zip(edges, edges[1:])]
    bits = [int(ms > 2) for ms in gaps[3::2]]
    expected = [4, 2] + [ms for bit in bits for ms in (1, 1 + 2*bit)] + [1]
    for ms, target in zip(gaps, expected):
        assert abs(ms - target) <= .15, (ms, target)
    return sum(bit << i for i, bit in enumerate(bits))


def check(r):
    assert r['status'] & 0x101 == 0
    tx = r['requests']
    n = 8 if r['mode'] == 'short' else 16
    assert [e[1] for e in tx] == [0, 1] * n
    bits = []
    for a, b in zip(tx[::2], tx[1::2]):
        width = (b[0] - a[0]) / 1e6
        assert .8 <= width <= 1.5 or 3.8 <= width <= 4.5, width
        bits.append(int(width < 2))
    assert all(6.8e6 <= b[0]-a[0] <= 8e6 for a, b in zip(tx[::2], tx[2::2]))
    value = int(''.join(map(str, bits[:8])), 2)
    assert value == r['value']
    if n == 16:
        inverse = int(''.join(map(str, bits[8:])), 2)
        assert inverse == (value ^ (254 if r['mode'] == 'bad' else 255))
    assert r['end'] - tx[-1][0] >= 60e6
    edges = r['edges']
    if r['mode'] != 'ok':
        assert not edges
        return 'silent'
    assert 6e6 <= edges[0][0] - tx[-1][0] <= 11e6
    assert edges[-1][0] < r['end']
    assert decode(edges) == value
    return value


if __name__ == '__main__':
    with open(sys.argv[1]) as f:
        records = [json.loads(line) for line in f]
    assert [(r['value'], r['mode']) for r in records] == CASES
    for r in records:
        print(r['value'], r['mode'], check(r))
