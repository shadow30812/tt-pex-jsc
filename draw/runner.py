"""Run a frozen entry against a separately written peer."""
import json
import sys
from pathlib import Path
import pexasm
from helpers import install, owner
from pexsim import Chip, regs as R
from transport import cases, peer, check


def model(i, fw, case):
    c = Chip(has_codec=[False,True], has_crc=[True,False])
    install(c, 0, fw)
    for j in range(13,19):
        owner(c,j,2)
    for word in case['tx']:
        c.write_reg(R.eng(0,'TXFIFO'),word)
    bit = case['initial']
    edges = []
    pads = 0
    for t in range(case['cycles']):
        c.step(2 | bit << 3)
        new = c.pins.uo_out >> 2
        if new != pads:
            pads = new
            edges.append([t,pads])
            bit = peer(i,case,edges)
        if c.engines[0].halted:
            break
    assert c.engines[0].halted and not c.engines[0].trapped, "completion"
    return edges,list(c.engines[0].rx.q)


def grade(directory, indices):
    failures = []
    for i in indices:
        try:
            fw = pexasm.assemble((directory/f'{i:02}.pex').read_text())
            for case in cases(i):
                edges,rx = model(i,fw,case)
                check(i,case,edges,rx)
                try:
                    check(i,case,[],rx)
                except AssertionError:
                    pass
                else:
                    raise ValueError('empty control accepted')
            print(i,'pass',len(fw.words),flush=True)
        except Exception as exc:
            failures.append(i)
            print(i,'FAIL',type(exc).__name__,str(exc)[:90],flush=True)


    return failures


if __name__ == '__main__':
    sys.exit(bool(grade(Path(sys.argv[1]),list(map(int,sys.argv[2:])) or range(1,13))))
