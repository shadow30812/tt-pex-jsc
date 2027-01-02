"""Run with PYTHONPATH=sw:sw/tests python draw/concurrency/compare.py."""
import json
import sys
from collections import Counter
from pathlib import Path

from helpers import install, owner
from pexasm import assemble
from pexsim import Chip


def dedicated(i):
    return assemble(f"""
.program lane{i}
.config set_base={13+i} set_count=1
.wrap_target
    wait 1 gpio {2+i}
    set pins, 1 [5]
    set pins, 0
    wait 0 gpio {2+i}
.wrap
""")


# G2,G3 form PC bits 2,3. Sample both every idle cycle, including
# simultaneous starts. The active handler outlasts a seven-cycle input.
shared = assemble("""
.program dispatch
.config in_base=0 set_base=13 set_count=2
poll: mov pc, pins
    nop
    nop
    nop
    set pins, 1 [5]
    set pins, 0
    jmp poll
    nop
    set pins, 2 [5]
    set pins, 0
    jmp poll
    nop
    set pins, 3 [5]
    set pins, 0
    jmp poll
""")


mirror = assemble("""
.program mirror
.config in_base=2 out_base=13 out_count=2
.wrap_target
    mov pins, pins
.wrap
""")


def programs(name):
    if name == 'dedicated':
        return [dedicated(0), dedicated(1)]
    return [{'dispatch': shared, 'mirror': mirror}[name]]


def simulate(name, starts):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    images = programs(name)
    for i, image in enumerate(images):
        install(chip, i, image)
    for i in range(2):
        owner(chip, 13+i, 2+i if len(images) == 2 else 2)
    trace = []
    for t in range(100):
        raw = sum(4 << i for i, lane in enumerate(starts)
                  if any(s <= t < s+7 for s in lane))
        trace.append(chip.step(uio_in=raw)["uo_out"] >> 2)
    assert trace[-1] == 0
    return trace


def score(trace, starts):
    result = Counter()
    for i, lane in enumerate(starts):
        bits = [v >> i & 1 for v in trace]
        pulses = [t for t, v in enumerate(bits) if v and not bits[t-1]]
        for t in pulses:
            assert bits[t:t+7] == [1]*6 + [0]
        for s in lane:
            hits = [t for t in pulses if s <= t < s+20]
            assert len(hits) <= 1
            if hits:
                pulses.remove(hits[0])
                result[hits[0]-s] += 1
            else:
                result["lost"] += 1
        assert not pulses
    return result


def expected(name, starts):
    """Predict the complete waveform directly from the request schedule."""
    trace = [0] * 100
    first = min(lane[0] for lane in starts)
    width = 7 if name == 'mirror' else 6
    for i, lane in enumerate(starts):
        for s in lane:
            rise = s + (4 if name == 'mirror' else 5)
            if name == 'dispatch' and s > first:
                # Dispatch resumes nine polls after the initial sample.
                sample = max(s, first + 9)
                if sample >= s + 7:
                    continue
                rise = sample + 5
            for t in range(rise, rise + width):
                trace[t] |= 1 << i
    return trace


def sweep(name, offsets, directories=()):
    total = Counter()
    records = []
    for d in offsets:
        starts = ([24, 64], [24+d, 80])
        trace = simulate(name, starts)
        assert trace == expected(name, starts), (name, d)
        records.append(dict(offset=d, trace=trace))
        if name != 'mirror':
            total.update(score(trace, starts))
    for directory in directories:
        path = Path(directory) / f'{name}.json'
        assert json.loads(path.read_text()) == records, path
        print(path, len(records), 'traces match')
    return total


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    for name in ('dispatch', 'dedicated', 'mirror'):
        control = sweep(name, [-12, 0, 12])
        result = sweep(name, range(-10, 11), sys.argv[1:])
        if name == 'mirror':
            print(name, '84 starts at 4 clocks, all 84 widths invalid (7 clocks)')
            continue
        assert control == {5: 12}
        print(name, result, "on time", result[5]+result[6])
        if name == 'dedicated':
            assert result == {5: 84}
        else:
            assert result == {5: 68, **dict.fromkeys(range(6, 12), 2), "lost": 4}
