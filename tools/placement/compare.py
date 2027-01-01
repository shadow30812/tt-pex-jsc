"""Emit all three arms and preserve refusals, model traces and raw images."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import pexasm
from partition import compile_pair
from pexsim import Chip
from helpers import install, owner, run

CASES = [(2,90), (8,300), (16,600), (18,660), (22,805), (24,900), (32,1200), (8,240)]
SEND = """.program send
.side_set 2
.config in_base=8 out_count=1 ss_base=14 out_base=16 out_shift=left
wait 1 pin 0 side 2"""
LOOP = """set x, 15 side 0
bit{0}: out pins, 1 side 0 [1]
jmp x--, bit{0} side 1 [1]
nop side 0"""


def manual(payload, split):
    send = [SEND]
    feed = ['.program feed', '.config in_base=8 autopush=1 push_thresh=16 chain_out=1',
            'wait 1 pin 0']
    for i in range(0, len(payload), 2):
        a, b = payload[i:i+2]
        if split:
            feed.extend([f'ldx {a}', f'ldx {b}', 'in x, 16'])
        else:
            side = 0 if i else 2
            send.extend([f'ldx {a} side {side}', f'ldx {b} side {side}',
                         f'mov osr, x side {side}', LOOP.format(i)])
    if split:
        send.extend([f'set y, {len(payload)//2-1} side 2', 'more: pull block side 0',
                     LOOP.format(0), 'jmp y--, more side 0'])
    feed.append('halt')
    send.append('halt side 2')
    return ['\n'.join(feed) if split else None, '\n'.join(send)]


def decode(samples, expected):
    if not samples or samples[0] & 3 != 2 or samples[-1] & 3 != 2:
        raise ValueError('idle')
    rises, falls, selects, releases, bits = [], [], [], [], []
    for t, (old, new) in enumerate(zip(samples, samples[1:]), 1):
        if (old ^ new) & 2:
            (releases if new & 2 else selects).append(t)
        if (old ^ new) & 1:
            if (old | new) & 2:
                raise ValueError('SCK outside select')
            if new & 1:
                if (old ^ new) & 4:
                    raise ValueError('MOSI changed at rising edge')
                rises.append(t)
                bits.append(str(new >> 2 & 1))
            else:
                falls.append(t)
    if len(selects) != 1 or len(releases) != 1 or len(rises) != len(falls):
        raise ValueError('framing')
    if any(f-r != 2 for r,f in zip(rises,falls)) or any(r-f < 2 for f,r in zip(falls,rises[1:])):
        raise ValueError('clock width')
    if ''.join(bits) != ''.join(f'{v:08b}' for v in expected):
        raise ValueError('payload')
    return releases[0]


def simulate(programs, payload):
    chip = Chip(has_codec=[False,True], has_crc=[True,False])
    for e, fw in enumerate(programs):
        if fw:
            install(chip, e, fw, CLKDIV_INT=1)
    for pin in (14,15,16):
        owner(chip,pin,3)
    run(chip, 40, 2, 255)
    samples, levels = [], []
    for _ in range(max(1300,40*len(payload))):
        samples.append(chip.step(10,255)['uo_out'] >> 3 & 7)
        levels.append(len(chip.engines[1].tx))
    return dict(samples=samples, peak=max(levels), levels=sorted(set(levels)),
                elapsed=decode(samples,payload))


def main(folder):
    folder.mkdir(parents=True,exist_ok=False)
    summary = []
    for n,budget in CASES:
        data = sha256(f'PEX Jan1 placement {n}'.encode()).digest()[:n]
        for arm in 'ABC':
            name = f'{arm}-{n}-{budget}'
            row = dict(name=name, payload=data.hex(), deadline=budget)
            summary.append(row)
            if arm == 'C':
                spec = dict(transaction='spi',hex=data.hex(),deadline_cycles=budget)
                try:
                    sources,row['plan'] = compile_pair(spec)
                except ValueError as exc:
                    row['refused'] = str(exc)
                    continue
            else:
                sources = manual(data,arm=='B')
            for i,src in enumerate(sources):
                if src:
                    (folder/f'{name}-{i}.pex').write_text(src+'\n')
            try:
                programs = [pexasm.assemble(src) if src else None for src in sources]
            except pexasm.AsmError as exc:
                if '64' not in str(exc.errors[0]):
                    raise
                row['refused'] = str(exc.errors[0])
                continue
            images = [dict(config=p.config,words=p.words) if p else None for p in programs]
            row['words'] = [len(p.words) if p else 0 for p in programs]
            result = simulate(programs,data)
            samples = result.pop('samples')
            row.update(result, within=result['elapsed'] <= budget)
            (folder/f'{name}.json').write_text(json.dumps(dict(images=images,samples=samples))+'\n')
    (folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    for row in summary:
        print(row['name'],row.get('words'),row.get('elapsed'),row.get('within'),row.get('refused','')[:65])


if __name__=='__main__':
    main(Path(sys.argv[1]))
