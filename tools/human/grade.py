"""Run a returned .pex file through the pin-only Verilator driver. Do not execute participant code."""
import json
import subprocess
import sys
from pathlib import Path

from pexasm import assemble
from regs import pex_regs as R

ANSWERS = {0x37: [2, 4], 0xb2: [4, 2], 0xe5: [2, 2, 2]}


def matches(expected, edges, ms):
    if not expected:
        return not edges
    if [v for t, v in edges] != [1, 0] * len(expected):
        return False
    if not ms <= edges[0][0] <= 3*ms:
        return False
    widths = [n for pulse in expected for n in (pulse, 2)][:-1]
    return all(abs(b-a-w*ms) <= ms/4 for (a, _), (b, _), w in zip(edges, edges[1:], widths))


def run(driver, source, scale):
    assert scale in (1, 100)
    fw = assemble(Path(source).read_text())
    assert 0 < len(fw.words) <= 64
    stream = ['spi 8000' + ''.join(f'{w:04x}' for w in fw.words)]
    cfg = dict(fw.config, CLKDIV_INT=5000//scale, CLKDIV_FRAC=0)
    writes = [(R.eng(0, getattr(R, 'E_'+k)), v) for k,v in cfg.items()]
    writes += [(R.PIN_OD,1), (R.PIN_INV_LO,1), (R.PIN_OWNER0,2), (R.CTRL,1), (R.eng(0,R.E_DBG),0)]
    stream.extend(f'spi 40{a:02x}{v:04x}' for a,v in writes)
    ms = 50000//scale
    cases = []

    def pins(d, c, n):
        stream.append(f'pin {252+d+2*c} {n*ms}')

    def case(value, width, bits=8, stuck=False):
        stream.append('mark')
        for i in range(bits):
            d = (value >> (7-i)) & 1
            pins(d, 0, width)
            pins(d, 1, 12 if stuck and i == bits-1 else 6-width)
        stream.append('mark')
        pins(1, 0, 40)
        cases.append([value, width, bits, stuck])

    pins(1, 0, 40)
    for width in (2, 3, 4):
        for v in (range(256) if scale == 100 else [0x37,0x36,0xb2,0xb3,0xe5,0xe4]):
            case(v, width)
    for high in (False, True):
        for n in range(1, 8):
            case(0xb2, 3, n, high)
            case(0xe5, 3)
    stream.append('mark')
    raw = subprocess.check_output([driver], text=True, input='\n'.join(stream)+'\n')
    marks, edges = [], []
    for line in raw.splitlines():
        op, t, *rest = line.split()
        if op == 'mark':
            marks.append(int(t))
        else:
            edges.append((int(t), int(rest[0])))
    assert len(marks) == 2*len(cases)+1
    assert not any(t < marks[0] for t, v in edges)
    failures = []
    for i, case_data in enumerate(cases):
        start, end, stop = marks[2*i:2*i+3]
        got = [(t-end, level) for t, level in edges if start <= t < stop]
        expected = ANSWERS.get(case_data[0]) if case_data[2] == 8 else None
        if not matches(expected, got, ms):
            failures.append([case_data, got])
    print(json.dumps(dict(scale=scale, words=len(fw.words), cases=len(cases), failures=failures)))
    return bool(failures)


if __name__ == '__main__':
    sys.exit(run(sys.argv[1], sys.argv[2], int(sys.argv[3])))
