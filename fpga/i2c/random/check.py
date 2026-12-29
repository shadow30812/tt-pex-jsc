"""Offline check of the ordered trial against all sampled wire bits."""
import json
import sys
from pathlib import Path


def check(path):
    cases = json.loads(Path(__file__).with_name('plan.json').read_text())['cases']
    rows = [json.loads(s) for s in Path(path).read_text().splitlines()]
    if len(cases) != 32 or len(rows) != 72:
        raise ValueError('incomplete run')
    holds, addrs, payloads = [], set(), 0
    for i, case in enumerate(cases):
        addr, miss = case['addr'], case['miss']
        if i % 4 == 0:
            load = rows.pop(0)
            if load['case'] != 'load' or load['addr'] != addr or addr in addrs:
                raise ValueError('unexpected load')
            addrs.add(addr)
            if sorted(len(c['data']) for c in cases[i:i+4]) != [2,4,6,8]:
                raise ValueError('length coverage')
        bad, good = rows.pop(0), rows.pop(0)
        if (bad['case'] != 'miss' or bad['word'] != miss or bad['ack'] is not False
                or miss >> 1 == addr or bad['samples'] != f'{miss:08b}1'):
            raise ValueError(f'wrong-address probe {i}')
        data = bytes.fromhex(case['data'])
        reply = bytes(b ^ 165 for b in data)
        expected = ''.join(f'{b:08b}0' for b in [2*addr, *data, 2*addr+1])
        expected += ''.join(f'{b:08b}0' for b in reply)[:-1] + '1'
        if (good['case'] != 'exchange' or good['addr'] != addr or good['level'] != 0
                or good['samples'] != expected or good['split'] != case['split']
                or good['fifo'] != data.hex() or good['tx'] != data.hex()
                or good['rx'] != reply.hex() or good['service_ns'] <= 0):
            raise ValueError(f'wire, FIFO or reply mismatch at {i}')
        holds.append(good['service_ns'])
        payloads += len(data)
    print(f'{len(addrs)} loads, 32 NACKs, 32 recoveries, {payloads} bytes each way')
    print(f'Service window {min(holds)/1e6:.3f} to {max(holds)/1e6:.3f} ms')


if __name__ == '__main__':
    check(sys.argv[1])
