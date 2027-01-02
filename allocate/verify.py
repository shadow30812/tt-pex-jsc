"""Exhaust the restricted binary grammar without assembler, compiler or model."""
import json
import sys
from pathlib import Path

if __package__:
    from .strict_json import read_json
else:
    from strict_json import read_json

from check import check, need


def binary(data, lo, hi):
    # Construct the reference opcodes, including the absolute loop targets.
    tx = [0x28a0]
    feed = [0x20a0]
    for i in range(len(data)//2):
        x, y = data[2*i:2*i+2]
        side = 0 if i else 0x800
        if lo <= i < hi:
            feed.extend([0x8000+x, 0x8000+y, 0x3020])
            if i != lo:
                continue
            target = len(tx)+1
            tx.extend([0x7040+side+hi-lo-1, 0x50a0, 0x702f, 0x4101,
                       0x580+target+2, 0xf000, 0xc0+target])
        else:
            tx.extend([0x8000+side+x, 0x8000+side+y, 0x60c1+side,
                       0x702f, 0x4101, 0x580+len(tx)+4, 0xf000])
    feed.append(0xf020)
    tx.append(0xf820)
    producer = dict(WRAP=len(feed)-1, EXECCTRL=0, SHIFTCTRL=0x4100, PINCTRL0=8)
    sender = dict(WRAP=len(tx)-1, EXECCTRL=2, SHIFTCTRL=0, PINCTRL0=0x608, PINCTRL1=0xe00)
    return [dict(words=feed, config=producer) if lo < hi else None,
            dict(words=tx, config=sender)]


def inventory(data, mark):
    for hi in range(len(data)//2+1):
        for lo in range(hi or 1):
            images = binary(data, lo, hi)
            elapsed, peak, _, samples = check(images, data)
            rises = [i for i in range(1, len(samples)) if samples[i]&1 and not samples[i-1]&1]
            yield (hi-lo, lo, rises[mark*8-1], elapsed, peak, images, samples)


def exact(actual, expected):
    # Python compares False, 0 and 0.0 equal. JSON distinguishes all three.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def audit(spec, root, captures):
    need(type(spec) is dict and set(spec) == {
        'hex', 'checkpoint_bytes', 'checkpoint_deadlines', 'release_deadline'
    } and type(spec['hex']) is str, 'invalid specification')
    deadlines = spec['checkpoint_deadlines']
    need(type(deadlines) is list and deadlines and
         all(type(v) is int and v >= 1 for v in [spec['release_deadline'], *deadlines]),
         'invalid deadlines')
    data = bytes.fromhex(spec['hex'])
    mark = spec['checkpoint_bytes']
    need(len(data) in range(2, 17, 2) and type(mark) is int and
         mark in range(2, len(data)+1, 2), 'invalid length or checkpoint')
    rows = read_json(root/'summary.json')
    need(type(rows) is list and len(rows) == len(deadlines), 'decision count')
    schedules = list(inventory(data, mark))
    artifacts, traces = set(), set()
    captures = set(captures) | {root/d for d in ('rtl', 'gate') if (root/d).is_dir()}
    release = spec['release_deadline']
    eligible = [s for s in schedules if s[3] <= release]
    earliest = min((s[2] for s in eligible), default=None)
    for i, (row, deadline) in enumerate(zip(rows, spec['checkpoint_deadlines'], strict=True)):
        name = f'frame-{i}'
        expected = dict(name=name, checkpoint=deadline, deadline=release, payload=data.hex())
        winner = min((s for s in eligible if s[2] <= deadline), default=None)
        if winner is None:
            expected.update(refused='checkpoint' if eligible else 'release', earliest=earliest)
            need(exact(row, expected), 'false refusal or evidence')
            continue
        count, start, edge, end, peak, images, samples = winner
        expected.update(count=count, start=start, edge=edge, elapsed=end, peak=peak, within=True,
                        words=[len(im['words']) if im else 0 for im in images])
        need(exact(row, expected), 'incorrect placement or cost')
        trace = samples + [samples[-1]]*(1300-len(samples))
        filename = f'{name}.json'
        traces.add(filename)
        artifacts.update(f'{name}-{e}.pex' for e, image in enumerate(images) if image)
        # Occupancy starts at zero and can change by at most one per tick.
        model = dict(images=images, samples=trace, peak=peak, elapsed=end,
                     levels=list(range(peak+1)))
        need(exact(read_json(root/filename), model), 'binary or model mismatch')
        for folder in captures:
            record = dict(samples=trace, elapsed=end, management=[])
            need(exact(read_json(folder/filename), record), 'capture mismatch')
    for folder in captures | {root}:
        files = {p.name for p in folder.glob('frame-*') if p.suffix in ('.pex', '.json')}
        expected = traces | artifacts if folder == root else traces
        need(files == expected, 'missing or unexpected evidence, including refusal artifacts')
    print(f'Checked {len(schedules)} schedules, {len(rows)} decisions and {len(captures)} capture sets')


if __name__ == '__main__':
    spec, root, *captures = map(Path, sys.argv[1:])
    audit(read_json(spec), root, captures)
