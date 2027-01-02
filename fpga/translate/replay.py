"""Keep the original timing tests. Report sender failures separately from decodes."""
import json
from pathlib import Path
from check import CASES, check, decode

root = Path(__file__).resolve().parent
for trial in ['first','second','third']:
    file = root/'evidence'/trial/'results.jsonl'
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    assert [(r['value'],r['mode']) for r in rows]==CASES
    failed = []
    wrong = []
    for i,r in enumerate(rows):
        try:
            check(r)
        except (AssertionError, IndexError):
            failed.append(i)
        try:
            if r['mode']=='ok':
                assert decode(r['edges'])==r['value']
            else:
                assert not r['edges']
        except (AssertionError, IndexError):
            wrong.append(i)
    print(trial, len(rows)-len(failed), 'strict, failed indices',failed,
          'output mismatches',wrong)
    expected = {'first': ([1,10,11],[10]), 'second': ([1,2,3,5],[]),
                'third': ([2,6,16,17],[])}
    assert (failed,wrong)==expected[trial]
