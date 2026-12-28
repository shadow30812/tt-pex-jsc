"""Independently reconstruct bytes from the sampled SDA levels at SCL high."""
import json
import sys
from pathlib import Path


def verify(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    cases = [None, '00','ff','5a','a5','01','80','3c','c3','69',None,'10ef00','b6']
    if len(rows) != len(cases):
        raise ValueError(f'expected {len(cases)} records, found {len(rows)}')
    waits = []
    for i,(row,stimulus) in enumerate(zip(rows,cases)):
        bits = row['samples']
        if len(bits)%9 or set(bits)-{'0','1'}:
            raise ValueError(f'bad bit record {i}')
        words = [(int(bits[k:k+8],2), int(bits[k+8])) for k in range(0,len(bits),9)]
        if stimulus is None:
            if words != [(0xa6,1)] or row['case'] != 'wrong-address' or row['ack'] is not False:
                raise ValueError(f'wrong address acknowledged at {i}')
            continue
        data = bytes.fromhex(stimulus)
        reply = bytes(b ^ 0xa5 for b in data)
        expected = [(0xa4,0)] + [(b,0) for b in data] + [(0xa5,0)]
        expected += [(b,int(j==len(reply)-1)) for j,b in enumerate(reply)]
        if words != expected or row['tx']!=stimulus or row['rx']!=reply.hex():
            raise ValueError(f'wrong payload or ACK at {i}: {words}')
        if row['case'] != ('stop-start' if i==9 else 'restart'):
            raise ValueError(f'unexpected sequence at {i}')
        indices = [9*(len(data)+2+j) for j in range(len(data))]
        expected_holds = [] if i==9 else indices
        if [index for index,_ in row['stretches']] != expected_holds:
            raise ValueError(f'unexpected recorded SCL holds at {i}')
        for index,ns in row['stretches']:
            if index not in indices or not 0 < ns < 200_000_000:
                raise ValueError(f'unexpected SCL hold at {i}:{index}')
            waits.append(ns)
    if not waits:
        raise ValueError('no sampled clock stretching')
    print(f'13/13 transactions, 13 bytes each way, {len(waits)} observed SCL holds')
    print(f'Pi wait range {min(waits)/1e6:.3f} to {max(waits)/1e6:.3f} ms')


if __name__ == '__main__':
    verify(sys.argv[1])
