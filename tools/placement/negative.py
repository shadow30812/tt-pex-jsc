"""Counterexamples for the restricted checker, with expected failure reasons."""
import json
from pathlib import Path
import sys
from copy import deepcopy
from check import check


def expect(reason, images, **kwargs):
    try:
        check(images, payload, **kwargs)
    except ValueError as e:
        if str(e) == reason:
            print('caught', reason)
            return
        raise
    raise RuntimeError('missed ' + reason)


folder = Path(sys.argv[1])
entry = next(row for row in json.loads((folder/'summary.json').read_text())
             if row['name']=='C-8-300')
payload = bytes.fromhex(entry['payload'])
base = json.loads((folder/'C-8-300.json').read_text())['images']
elapsed = check(base,payload)[0]
expect('deadline',base,available=elapsed-1)
expect('pin ownership',base,owners=(3,2,3))
bad = deepcopy(base)
bad[0]['words'][1] ^= 1
expect('payload',bad)
bad = deepcopy(base)
bad[0]['words'][3] = 0xf000
expect('FIFO handoff',bad)
bad = deepcopy(base)
del bad[0]['words'][-4:-1]
bad[0]['config']['WRAP'] -= 3
expect('missing payload',bad)
bad = deepcopy(base)
bad[1]['words'][-2] ^= 1
expect('word loop',bad)
