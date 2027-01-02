"""From root: PYTHONPATH=sw:sw/tests:draw/concurrency python3 duel/rival/check.py"""
import json
import sys
from collections import Counter
from pathlib import Path

from compare import score
from helpers import install, owner
from pexasm import assemble
from pexsim import Chip


rival = assemble(Path(__file__).with_name('rival.pex').read_text())


def setup():
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    install(chip, 0, rival)
    for pin in (13, 14):
        owner(chip, pin, 2)
    return chip


def replay(chip, d, first=24):
    starts = ([first, 64], [first+d, 80])
    trace = []
    for t in range(100):
        raw = sum(4 << i for i, lane in enumerate(starts)
                  if any(s <= t < s+7 for s in lane))
        trace.append(chip.step(uio_in=raw)['uo_out'] >> 2)
    # Independent prediction of all six output bits, including idle time.
    latency_a = {-1: 6, -3: 7, -4: 6, -5: 7, -6: 6}.get(d, 5)
    expected = [0] * 100
    for lane, rises in enumerate(((first+latency_a, 69), (first+d+5, 85))):
        for rise in rises:
            for t in range(rise, rise+6):
                expected[t] |= 1 << lane
    assert trace == expected, (d, first, trace)
    assert score(trace, starts) == Counter([latency_a, 5, 5, 5])
    return dict(offset=d, trace=trace), score(trace[:60], ([first], [first+d]))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable Python assertions')
    total = Counter()
    records = []
    continuous = setup()
    for d in range(-10, 11):
        result = replay(continuous, d)
        assert result == replay(setup(), d)
        records.append(result[0])
        total.update(result[1])
    assert total == {5: 37, 6: 3, 7: 2}
    for first in (16, 23, 29):
        for d in range(-12, 13):
            replay(continuous, d, first)
    print(len(rival.words), 'words, initial latencies', dict(total))
    print('40/42 on time, 42/42 recovery, 75 shifted controls passed')
    for path in sys.argv[1:]:
        assert json.loads(Path(path).read_text()) == records, path
        print(path, 'matches')
    if len(sys.argv) == 1:
        print(json.dumps(records))
