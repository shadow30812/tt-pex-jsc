"""Compare archived RTL/M6 pad records aligned on FRAME with fresh model results."""
from judge import CASES, trial, assemble, Path
import json

root = Path(__file__).resolve().parents[1]
image = assemble((root/'reed.pex').read_text())
records = []
for grant in (0,1):
    for payload in CASES:
        trace = trial(image,payload,grant)
        records.append(trace[next(i for i,v in enumerate(trace) if v):])
assert records == json.loads((root/'hdl.json').read_text())
print('Reedlink', len(records), 'aligned pad matches')
