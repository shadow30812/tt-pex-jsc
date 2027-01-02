"""Evaluate a predeclared fivefold time dilation with the same relative tolerances."""
import json
from pathlib import Path
from check import CASES, check

base = Path(__file__).resolve().parent
slow = base/'evidence/slow'
normal = json.loads((base/'images.json').read_text())
for address in ['4040','404f']:
    n = next(i for i,w in enumerate(normal) if w.startswith(address))
    add = int(address=='404f')
    normal[n] = address + f'{5*(int(normal[n][4:],16)+add)-add:04x}'
assert normal==json.loads((slow/'images.json').read_text())


def normalize(row):
    return dict(row, end=row['end']/5, **{k:[[t/5,v] for t,v in row[k]]
                                        for k in ('edges','requests')})


if __name__=='__main__':
    records = [json.loads(line) for line in (slow/'results.jsonl').read_text().splitlines()]
    assert [(r['value'], r['mode']) for r in records]==CASES
    from check import decode
    failed = []
    for i,record in enumerate(records):
        r = normalize(record)
        try:
            check(r)
        except AssertionError:
            failed.append(i)
        if r['mode']=='ok':
            assert decode(r['edges'])==r['value']
        else:
            assert not r['edges']
    assert failed==[15]
    print('slow profile: 17/18 strict, input 15 exceeded width, 18 expected outputs')
