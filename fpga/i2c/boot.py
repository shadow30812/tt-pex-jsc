"""Run with PYTHONPATH=sw:sw/tests from the checkout. Output 9-bit SPI records."""
from helpers import firmware
from regs import pex_regs as R


def frame(*bs):
    for i,b in enumerate(bs):
        print(f'{b+256*(i==len(bs)-1):03x}')


def write(a,w):
    frame(0x40,a,w>>8,w&255)

p=firmware("i2c_target")
frame(0x80,0,*(b for w in p.words for b in (w>>8,w&255)))
for key,value in p.config.items():
    write(R.eng(0,getattr(R,'E_'+key)),value)
write(R.PIN_OD,3)
write(R.eng(0,R.E_TXFIFO),0x52)
write(R.CTRL,1)
write(R.eng(0,R.E_DBG),0)
write(R.PIN_OWNER0,0x12)
# Service loop. Read FIFO_STAT, pop one RX word, push one TX word.
frame(0,R.eng(0,R.E_FIFO_STAT),0,0,0)
frame(0xc8,0,0,0)
frame(0xc0,0,0)
