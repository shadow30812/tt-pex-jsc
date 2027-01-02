"""Grading on physical pad values, including grant changes outside the pulse."""
import sys
from pathlib import Path

from helpers import install, owner, go
from pexasm import assemble
from pexsim import Chip, regs as R
from reedpeer import check

CASES = [[0], [0x7d], [0x7e], [0xff, 1], [0x7e, 0x7d],
         [0x7d, 0x7d, 0x7e], [0x7c, 0x7f, 0x80], [0x81, 0, 0xfe]]


def trial(image, payload, grant):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    install(chip, 0, image, start=False)
    for i in range(13,16):
        owner(chip,i,2)
    for w in [len(payload), *payload]:
        chip.write_reg(R.eng(0,'TXFIFO'), w)
    go(chip, 0)
    trace = []
    pushed = None
    phase = 0
    e = chip.engines[0]
    for t in range(8193):
        pads = chip.pins.uo_out >> 2
        if phase==0 and pads&1:
            phase = 1
        if phase==1 and pads&2:
            phase = 2
        if phase==2 and not pads&2:
            phase = 3
        level = grant if phase in (1,2) or (phase==3 and trace[-1]&2) else 1-grant
        trace.append(pads)
        if e.rx.q and pushed is None:
            pushed = t
        if e.halted:
            break
        chip.step(2, level << 2)
    assert t<=8192 and e.halted and not e.trapped, 'completion'
    fall = check(trace,payload,grant)
    assert pushed is not None and pushed > fall and list(e.rx.q)==[grant], 'status'
    assert not e.tx.q, 'consumption'
    return trace


if __name__=='__main__':
    image = assemble(Path(sys.argv[1]).read_text())
    assert image.config.get('CLKDIV_INT',1)==1 and image.config.get('CLKDIV_FRAC',0)==0
    for grant in (0,1):
        traces = [trial(image,p,grant) for p in CASES]
        print(grant, len(traces), 'pass, words',len(image.words),'lengths',list(map(len,traces)))
