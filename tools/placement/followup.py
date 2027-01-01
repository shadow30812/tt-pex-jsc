"""Post-comparison extension. Do not count these as frozen compiler results."""
import json
from hashlib import sha256
from pathlib import Path
import sys

import pexasm
from partition import compile_pair
from partition.packed import candidates
from compare import CASES, simulate
from check import check, need


def images(programs):
    return [dict(config=p.config,words=p.words) for p in programs]


def sweep():
    counts = [0,0]
    for n in range(2,51):
        data = bytes((n*19 + i*127) % 256 for i in range(n))
        for sources, plan in candidates(data):
            try:
                pair = list(map(pexasm.assemble,sources))
            except pexasm.AsmError as exc:
                need('IMEM holds 64' in str(exc.errors[0]), 'unexpected rejection')
                counts[1] += 1
                continue
            t,peak,stalls,_ = check(images(pair),data,available=2000)
            need((t+2,peak,stalls) == (plan['bound_cycles'],plan['peak'],plan['empty_waits']),
                 'FIFO or deadline')
            counts[0] += 1
    print('Schedules checked and capacity refusals',counts)


def emit(path):
    path.mkdir()
    rows = []
    for n,budget in CASES+[(17,680),(31,1200),(48,1800)]:
        payload = sha256(f'PEX Jan1 placement {n}'.encode()).digest()[:n]
        if n > 32:
            payload += bytes(range(n-32))
        name = f'D-{n}-{budget}'
        row = dict(name=name,payload=payload.hex(),deadline=budget)
        rows.append(row)
        try:
            sources,plan = compile_pair(dict(transaction='spi',packing='pairs',
                                             hex=payload.hex(),deadline_cycles=budget))
        except ValueError as exc:
            need((n,budget) == (8,240) and 'cycles' in str(exc),'unexpected refusal')
            row['refused'] = str(exc)
            continue
        programs = list(map(pexasm.assemble,sources))
        pair = images(programs)
        result = simulate(programs,payload)
        samples = result.pop('samples')
        t,peak,stalls,expected = check(pair,payload,available=budget)
        need(samples[:len(expected)] == expected and t == result['elapsed'], 'waveform')
        need(t+2 == plan['bound_cycles'] <= budget and peak == result['peak'] == plan['peak'],
             'schedule')
        row.update(result,words=plan['words'],plan=plan,within=True)
        (path/(name+'.json')).write_text(json.dumps(dict(images=pair,samples=samples))+'\n')
        print(name,plan['words'],t,peak,stalls)
    (path/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__ == '__main__':
    sweep()
    emit(Path(sys.argv[1]))
