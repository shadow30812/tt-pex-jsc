"""Check the pulse images at divider one with timestamps scaled to board units."""
import pexasm
from pexsim import Chip, regs as R
from helpers import install, owner
from build import build,source
from check import check

for case in build():
    c=Chip()
    install(c,0,pexasm.assemble(source(case['name'])))
    c.write_reg(R.GLOBAL['PIN_OD'],1)
    c.write_reg(R.GLOBAL['PIN_INV_LO'],1)
    owner(c,0,2)
    c.write_reg(R.eng(0,'TXFIFO'),case['value'])
    edges=[]
    old=1
    for tick in range(6000):
        c.step(10 if tick<20 else 2,255)
        level=1-(c.pins.uio_oe & 1)
        if level!=old:
            edges.append([tick*case['divider']*20,level])
            old=level
    print(case['name'],check(dict(case,edges=edges,status=c.read_reg(R.GLOBAL['STATUS']))))
