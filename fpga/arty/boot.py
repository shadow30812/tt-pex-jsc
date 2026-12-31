"""Generate a finite configuration stream. No runtime SPI service."""
import json
import pexasm
import partition
from regs import pex_regs as R


def frame(*bs):
    for i, b in enumerate(bs):
        print(f'{b+256*(i==len(bs)-1):03x}')


def write(a, w):
    frame(0x40, a, w >> 8, w & 255)


from host.pex_eth_variable import variable_pair
for e,p in enumerate(variable_pair()):
    frame(0x80 | (e << 4), 0, *(b for w in p.words for b in (w >> 8, w & 255)))
    for k,v in dict(p.config,CLKDIV_INT=1).items():
        write(R.eng(e,getattr(R,'E_'+k)),v)
write(R.PIN_OWNER0,3)
write(R.PIN_OWNER3,2 << 12)
write(R.CTRL,3)
for e in (0,1):
    write(R.eng(e,R.E_DBG),0)
