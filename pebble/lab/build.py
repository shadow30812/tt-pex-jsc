"""Embed both grader runs for offline file:// viewing. Run after generating records."""
from pathlib import Path
import json

lab = Path(__file__).resolve().parent
root = lab.parent
data = []
for order, folder in [('msb', 'entries'), ('lsb', 'lsb')]:
    records = json.loads((root / 'records' / f'{order}.json').read_text())
    src = [(root / folder / f'e{i}.pex').read_text() for i in range(2)]
    assert len(records) == 8
    data.append(dict(records=records, src=src))
assert [(r['q'], r['word']) for r in data[0]['records']] == [
    (r['q'], r['word']) for r in data[1]['records']]
(lab / 'data.js').write_text('const profiles = ' + json.dumps(data, separators=(',', ':')) + ';\n')
