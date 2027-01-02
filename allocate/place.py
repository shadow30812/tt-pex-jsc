"""Schedule one optional FIFO burst anywhere in a mode-zero SPI frame."""
import argparse
import json
from pathlib import Path

if __package__:
    from .strict_json import read_json
else:
    from strict_json import read_json

import pexasm
from compare import SEND, LOOP, simulate


def schedule(n, mark, start, count):
    tick = 5  # first instruction after synchronized WAIT, observed at pads
    for i in range(n):
        streamed = start <= i < start + count
        if streamed and i == start:
            tick += 1  # SET Y
            tick = max(tick, 8)  # first push visible after two loads and IN
        tick += 68 if streamed else 69
        if i + 1 == mark:
            checkpoint = tick - 4 if streamed else tick - 3
    return checkpoint, tick


def compile_frame(data, mark, deadline, release):
    n = len(data)//2
    choices = [(0, 0)] + [(i, k) for k in range(1, n+1) for i in range(n-k+1)]
    best = None
    for start, count in choices:
        edge, end = schedule(n, mark, start, count)
        if end <= release:
            best = edge if best is None else min(best, edge)
            if edge <= deadline:
                return dict(start=start, count=count, edge=edge, elapsed=end)
    return dict(refused='release' if best is None else 'checkpoint', earliest=best)


def emit(data, start, count):
    feed = ['.program burst', '.config in_base=8 autopush=1 push_thresh=16 chain_out=1',
            'wait 1 pin 0']
    send = [SEND]
    for i in range(len(data)//2):
        a, b = data[2*i:2*i+2]
        side = 0 if i else 2
        if start <= i < start + count:
            feed.extend([f'ldx {a}', f'ldx {b}', 'in x, 16'])
            if i == start:
                send.extend([f'set y, {count-1} side {side}', 'burst: pull block side 0',
                             LOOP.format(i), 'jmp y--, burst side 0'])
        else:
            send.extend([f'ldx {a} side {side}', f'ldx {b} side {side}',
                         f'mov osr, x side {side}', LOOP.format(i)])
    feed.append('halt')
    send.append('halt side 2')
    return ['\n'.join(feed)+'\n' if count else None, '\n'.join(send)+'\n']


def build(spec, root):
    fields = {'hex', 'checkpoint_bytes', 'checkpoint_deadlines', 'release_deadline'}
    if type(spec) is not dict or set(spec) != fields or type(spec['hex']) is not str:
        raise ValueError('invalid frame declaration')
    data = bytes.fromhex(spec['hex'])
    mark = spec['checkpoint_bytes']
    deadlines = spec['checkpoint_deadlines']
    release = spec['release_deadline']
    if not (2 <= len(data) <= 16 and len(data)%2 == 0 and type(mark) is int
            and 2 <= mark <= len(data) and mark%2 == 0 and type(deadlines) is list
            and deadlines and all(type(d) is int and d > 0 for d in deadlines+[release])):
        raise ValueError('expected 1..8 pairs, even byte checkpoint and positive deadlines')
    root.mkdir()
    rows = []
    for i, deadline in enumerate(deadlines):
        name = f'frame-{i}'
        row = compile_frame(data, mark//2, deadline, release)
        rows.append(dict(row, name=name, checkpoint=deadline, deadline=release, payload=data.hex()))
        if 'refused' in row:
            print(deadline, row)
            continue
        sources = emit(data, row['start'], row['count'])
        programs = [pexasm.assemble(src) if src else None for src in sources]
        for e, src in enumerate(sources):
            if src:
                (root/f'{name}-{e}.pex').write_text(src)
        images = [dict(words=p.words, config=p.config) if p else None for p in programs]
        trace = simulate(programs, data)
        rows[-1].update(within=True, words=[len(p.words) if p else 0 for p in programs],
                        peak=trace['peak'])
        (root/f'{name}.json').write_text(json.dumps(dict(images=images, **trace))+'\n')
        print(deadline, rows[-1])
    (root/'summary.json').write_text(json.dumps(rows, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(read_json(args.spec), args.output)
