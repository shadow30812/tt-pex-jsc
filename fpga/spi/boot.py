"""Run with PYTHONPATH=sw:sw/tests from the checkout. Output 9-bit SPI records."""
from helpers import firmware
from pathlib import Path
import pexasm
from regs import pex_regs as R


def frame(*bs):
    for i,b in enumerate(bs):
        print(f'{b+256*(i==len(bs)-1):03x}')


def write(a,w):
    frame(0x40,a,w>>8,w&255)


for e,name in enumerate(('uart_checked','rdid')):
    p=pexasm.assemble(Path(__file__).with_name("rdid.pex").read_text()) if e else firmware(name)
    frame(0x80|(e<<4),0,*(b for w in p.words for b in (w>>8,w&255)))
    cfg=p.config.copy()
    if e:
        cfg.update(CLKDIV_INT=12500)
    else:
        cfg.update(CLKDIV_INT=54,CLKDIV_FRAC=65)
    for k,v in cfg.items():
        write(R.eng(e,getattr(R,'E_'+k)),v)
write(R.PIN_OWNER2,3 << 12)
write(R.PIN_OWNER3, 3 | (3 << 3) | (3 << 6))
write(R.CTRL,3)
for e in (1,0):
    write(R.eng(e,R.E_DBG),0)
