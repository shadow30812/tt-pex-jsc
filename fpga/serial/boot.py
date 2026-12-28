"""Run with PYTHONPATH=sw:sw/tests from the checkout. Output 9-bit SPI records."""
from helpers import firmware
from regs import pex_regs as R


def frame(*bs):
    for i,b in enumerate(bs):
        print(f'{b+256*(i==len(bs)-1):03x}')


def write(a,w):
    frame(0x40,a,w>>8,w&255)

from host.pex_examples import EXAMPLES

for name, divider in [('lin',651), ('dmx512',50)]:
    p=firmware(name)
    frame(0x80,0,*(b for w in p.words for b in (w>>8,w&255)))
    for k,v in dict(p.config,CLKDIV_INT=divider).items():
        write(R.eng(0,getattr(R,'E_'+k)),v)
    write(R.CTRL,1)
    write(R.PIN_OWNER0,2)
    for word in EXAMPLES[name][2]:
        write(R.eng(0,R.E_TXFIFO),word)
    write(R.eng(0,R.E_DBG),0)
