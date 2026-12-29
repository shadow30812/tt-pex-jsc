"""Independently decode the controller's sampled wires, including ACKs."""
import json
import sys
from pathlib import Path

records = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert len(records) == 33 and records[0]['samples'] == '101001101'
assert records[0]['ack'] is False
ids = bytes(row['value'] for row in records[2:5])
assert ids not in (bytes(3), b'\xff'*3) and len(set(ids)) > 1
reads = held = 0
for row in records[1:]:
    keys = row['selectors']
    offset = keys[-1] if keys else 255
    expected = ids[offset] if offset < 3 else 255
    prefix = [0xa4, *keys] if keys else []
    assert row['samples'] == ''.join(f'{v:08b}0' for v in [*prefix, 0xa5]) + f'{expected:08b}1'
    assert row['value'] == expected
    if offset < 3:
        reads += 1
        held += bool(row['stretches'])
assert held > 0
print('ID', ids.hex(), 'valid reads', reads, 'observed holds', held, 'invalid/missing', 32-reads)
