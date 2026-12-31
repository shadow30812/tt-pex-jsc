"""Reproducible active-low pulse challenges. Run from the checkout with PYTHONPATH=sw:sw/tests."""
import argparse
import json
import random
from pathlib import Path

SEED = 20261231
RTL_CASES = 13


def challenge(index):
    """Peer specification. No learner code or PEX model calls."""
    rng = random.Random(SEED + index)
    width = 4 + index % 13
    key = rng.randrange(1, (1 << width) - 1)  # neither all short nor all long
    short = rng.randint(1100, 1500)
    long = rng.randint(3450, 4150)
    cell = rng.randint(6000, 7300)
    return dict(width=width, key=key, short=short, long=long, cell=cell,
                flip=rng.randrange(width))


def pulses(index, trial):
    """Training and challenge use different jitter. Every wrong request flips one bit."""
    spec = challenge(index)
    rng = random.Random(10 * (SEED + index) + trial)
    key = spec['key'] ^ ((1 << spec['flip']) if trial == 1 else 0)
    for k in reversed(range(spec['width'])):
        duration = spec['short'] if key >> k & 1 else spec['long']
        if trial == 3:
            duration = spec['short']  # ambiguous training frame
        jitter = 40 if trial in (0, 3) else 120
        yield duration + rng.randint(-jitter, jitter), spec['cell']


def records(index, trial):
    t = 65000
    result = []
    for low, period in pulses(index, trial):
        result.extend([(t % 65536, 0), ((t + low) % 65536, 1)])
        t += period
    return result


def replay(i, fw, div):
    """Scale intervals to two clocks per engine tick for the model sweep."""
    from helpers import install, owner, run
    from pexsim import Chip
    chip = Chip(has_crc=[True, False], has_codec=[False, True])
    install(chip, 1, fw, CLKDIV_INT=2)
    owner(chip, 0, 3)
    run(chip, 40, 8, 255)
    for trial in (1, 2):
        trace = []
        for low, period in pulses(i, trial):
            down = round(2 * low / div)
            last = len(trace)
            trace.extend(run(chip, down, 0, 255))
            trace.extend(run(chip, round(2 * period / div) - down, 8, 255))
        trace.extend(run(chip, 64, 8, 255))
        active = [t for t, v in enumerate(trace) if v['uio_oe'] & 1]
        if trial == 1:
            assert not active, (i, active)
        else:
            assert len(active) == 16 and active[0] > last and active[-1] - active[0] == 15, (i, active)
            assert all(not trace[t]['uio_out'] & 1 for t in active)


def check():
    from host.pex_learn import learn
    summary = dict(seed=SEED, accepted=0, ambiguous=0, truncated=0, duplicate_level=0,
                   bad_period=0)
    for i in range(256):
        spec = challenge(i)
        edges = records(i, 0)
        fw, div, key, cell = learn(edges)
        assert (key, cell) == (spec['key'], spec['cell']) and 0 < div and len(fw.words) <= 64, i
        replay(i, fw, div)
        summary['accepted'] += 1
        late = [(t if j < 2 else (t + 2500) % 65536, v) for j, (t, v) in enumerate(edges)]
        for reason, invalid in [('ambiguous', records(i, 3)), ('truncated', edges[:-1]),
                                ('duplicate_level', [edges[1]] + edges[1:]), ('bad_period', late)]:
            try:
                learn(invalid)
            except ValueError:
                summary[reason] += 1
            else:
                raise AssertionError((i, reason))
    return summary


def audit(folder):
    """Rebuild the expected inputs and programs, then check the stored pin records."""
    from host.pex_learn import learn
    import xml.etree.ElementTree as ET
    cases = ET.parse(folder / 'rtl.xml').findall('.//testcase')
    assert len(cases) == RTL_CASES + 1
    assert {c.get('name') for c in cases} == {f'unknown/index={i}' for i in range(RTL_CASES + 1)}
    assert all(c.get('classname') == 'bench.rtl_unknown' and
               all(c.find(tag) is None for tag in ('failure', 'error', 'skipped')) for c in cases)
    paths = sorted(folder.glob('unknown-*.json'))
    assert len(paths) == RTL_CASES + 1, (folder, len(paths))
    for i, path in enumerate(paths):
        record = json.loads(path.read_text())
        assert path.name == f'unknown-{i:02}.json' and record['index'] == i
        ambiguous = i == RTL_CASES
        assert record['ambiguous'] is ambiguous
        samples = record['samples']
        offset = samples[0][0] - 65000
        expected = [[(t + offset) % 65536, level] for t, level in records(i, 3 if ambiguous else 0)]
        assert samples == expected, path
        if ambiguous:
            try:
                learn(samples)
            except ValueError as exc:
                assert record['rejection'] == str(exc)
            else:
                raise AssertionError(path)
            continue
        fw, div, key, cell = learn(samples)
        assert key == record['key'] == challenge(i)['key']
        assert cell == record['cell'] == challenge(i)['cell']
        assert record['div'] == div and record['words'] == list(fw.words)
        start, stop = record['reply_after_last_fall']
        assert 0 < start < stop and stop - start == 8 * div and record['host_frames'] == 0
    print(f'{RTL_CASES} stimulus and reply records, one ambiguous capture checked')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path)
    parser.add_argument('--audit', type=Path, help='check an RTL capture directory')
    args = parser.parse_args()
    if args.audit:
        audit(args.audit)
    result = json.dumps(check(), indent=2)
    if args.out:
        args.out.write_text(result + '\n')
    print(result)
