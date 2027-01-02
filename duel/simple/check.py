"""A 12-bit programmable sequencer and independent draw waveform checks."""
from collections import Counter
from itertools import product


def drive(value, clocks, target):
    assert 0 <= value < 4 and 1 <= clocks <= 8 and 0 <= target < 32
    return (3 << 10) | (value << 8) | ((clocks - 1) << 5) | target


def test(mask, target):
    assert mask in (1, 2) and 0 <= target < 32
    return (mask << 10) | target


def execute(rom, samples):
    """One instruction sequencer. No knowledge of time, requests or deadlines."""
    pc = delay = out = 0
    for pins in samples:
        if delay:
            delay -= 1
        else:
            word = rom[pc]
            op, target = word >> 10, word & 31
            if op == 0:
                pc = pins
            elif op == 3:
                out, delay, pc = (word >> 8) & 3, (word >> 5) & 7, target
            else:
                pc = target if pins & op else (pc + 1) & 31
        yield out


# 0 dispatches directly on the input vector. Both programs clear and return.
SOLO = [0, drive(1, 6, 2), drive(0, 1, 0)]
SERIAL = [0, *(drive(v, 6, 4) for v in (1, 2, 3)), drive(0, 1, 0)]


def overlap():
    rom = [0, drive(1, 1, 5), drive(2, 1, 16), drive(3, 6, 4), drive(0, 1, 0)]
    for first in (1, 2):
        second = 3 ^ first
        base = len(rom)
        rom.extend([
            test(second, base+6), drive(first, 1, base+2),  # ticks 2,3
            test(second, base+8), drive(first, 1, base+4),  # ticks 4,5
            test(second, base+10),                          # tick 6
            drive(0, 1, 0),                               # no overlap
            drive(3, 4, base+7), drive(second, 2, 4),      # start at 3
            drive(3, 2, base+9), drive(second, 4, 4),      # start at 5
            drive(second, 6, 4),                          # start at 7
        ])
    return rom


def run(images, starts, length=100):
    raw = [sum(1 << i for i, lane in enumerate(starts)
               if any(s <= t < s+7 for s in lane)) for t in range(length)]
    samples = [0, 0] + raw[:-2]
    if len(images) == 1:
        outputs = list(execute(images[0], samples))
    else:
        a = execute(images[0], (p & 1 for p in samples))
        b = execute(images[1], (p >> 1 for p in samples))
        outputs = [x | y << 1 for x, y in zip(a, b)]
    return [0, 0] + outputs[:-2]


def predict(starts, mode):
    """Closed form for the draw only. Return rise ticks or None for a loss."""
    first = min(lane[0] for lane in starts)
    rises = []
    for s, recovery in starts:
        gap = s - first
        rise = s + 5
        if mode == 'serial' and 0 < gap < 8:
            rise = None if gap == 1 else first + 13
        if mode == 'overlap' and gap in (1, 3, 5, 7):
            rise += 1
        rises.append((rise, recovery + 5))
    return rises


def measure(trace, starts):
    """Check every high run and pair rises in order for lossless traces."""
    assert all(0 <= p <= 3 for p in trace)
    delays = []
    for i, lane in enumerate(starts):
        bits = [p >> i & 1 for p in trace]
        assert bits[-1] == 0
        rises = [t for t, b in enumerate(bits) if b and not bits[t-1]]
        assert len(rises) == len(lane), (starts, rises)
        for s, t in zip(lane, rises):
            assert bits[t:t+7] == [1]*6 + [0]
            delays.append(t-s)
    return delays


def draw(mode, images):
    initial, recovery = Counter(), Counter()
    for offset in range(-10, 11):
        starts = ([24, 64], [24+offset, 80])
        trace = run(images, starts)
        rises = predict(starts, mode)
        expected = [sum(1 << i for i, lane in enumerate(rises)
                        if any(r is not None and r <= t < r+6 for r in lane))
                    for t in range(100)]
        assert trace == expected, (mode, offset)
        for (s, u), (r, v) in zip(starts, rises):
            initial['lost' if r is None else r-s] += 1
            recovery[v-u] += 1
    assert recovery == {5: 42}
    print(mode, [len(r) for r in images], 'words, initial', dict(initial),
          'recovery', dict(recovery))
    return initial


def bounded(images):
    lanes = [()] + [(t,) for t in range(18)]
    lanes += [(s, t) for s in range(18) for t in range(s+13, 18)]
    delays = Counter()
    for starts in product(lanes, repeat=2):
        delays.update(measure(run(images, starts, 36), starts))
    print(len(lanes)**2, 'schedules', dict(delays))
    assert sum(delays.values()) == 3264 and set(delays) <= {5, 6}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    shared, dual = [overlap()], [SOLO, SOLO]
    assert draw('serial', [SERIAL]) == {5: 28, **dict.fromkeys(range(6, 12), 2), 'lost': 2}
    assert draw('overlap', shared) == {5: 34, 6: 8}
    assert draw('dual', dual) == {5: 42}
    bounded(shared)
    bounded(dual)
    starts = ([6], [0, 12])
    for images, expected in ((shared, [5, 5, 7]), (dual, [5, 5, 5])):
        delays = measure(run(images, starts, 36), starts)
        assert delays == expected
        print('spacing 12:', delays)
