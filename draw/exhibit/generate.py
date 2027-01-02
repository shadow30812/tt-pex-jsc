"""Run PYTHONPATH=sw:sw/tests python draw/exhibit/generate.py at repository root."""
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'concurrency'))
from compare import simulate, score

records = {}
for d in range(-10, 11):
    starts = ([24, 64], [24+d, 80])
    records[d] = []
    for name in ('dispatch', 'dedicated'):
        trace = simulate(name, starts)
        assert sum(score(trace, starts).values()) == 4
        assert trace[69:75] == [1]*6 and trace[85:91] == [2]*6
        for i in range(2):
            records[d].append(next((t for t, value in enumerate(trace[:60])
                                    if value & (1 << i)), None))
source = (here.parents[1] / 'challenge/traces.js').read_text()
row = json.loads(source.partition(' = ')[2].strip().rstrip(';'))['fastest'][0]['rows'][1]
assert row['passed'] and row['observed'] == 253 and row['scl_low'] == 367
assert row['delays'] == [43, 43] and row['attempts'][0]['busy']
assert [(r['start']-row['A'], r['end']-row['A']) for r in row['attempts']] == [(15,132),(139,354)]
(here / 'samples.js').write_text('const samples = ' + json.dumps(records, indent=1) + ';\n')
