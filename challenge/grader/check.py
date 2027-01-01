"""Check RTL pin captures and FIFO retirement, optionally matching functional gates."""
import json
from pathlib import Path
import sys


def verify(rtl, gate=None):
    raw = (rtl/'result.json').read_bytes()
    data = json.loads(raw)
    events = json.loads((rtl/'witness.json').read_bytes())
    rows = data['rows']
    if not data['passed'] or data['management'] or len(rows) != 34 or len(events) != 102:
        raise ValueError('incomplete RTL run')
    latency = []
    for i, row in enumerate(rows):
        s, token, push = events[3*i:3*i+3]
        attempts = row['attempts']
        m, c = row['measurement'], row['check']
        result = 254 if row['busy'] == 2 else m if m <= 253 and m ^ c == 255 else 255
        if not (row['passed'] and row['expected'] == result == row['observed']
                and s[1:] == ['tx_pop', row['selector']]
                and token[1:] == ['tx_pop', 0xffff]
                and push[1:] == ['chain_push', result << 8]
                and row['start'] < s[0] < token[0] < attempts[0]['start']
                and row['A'] < token[0] and attempts[-1]['end'] < push[0] < row['A'] + 640):
            raise ValueError(f'case {i+1} witness mismatch')
        latency.append(push[0]-row['A'])
    if gate is not None and raw != (gate/'result.json').read_bytes():
        raise ValueError('gate trace differs')
    print(f'{len(rows)} passed, worst push at A+{max(latency)}, gate compared={bool(gate)}')


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
