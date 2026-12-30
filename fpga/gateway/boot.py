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


spec = json.loads((partition.HERE / 'examples/gateway.json').read_text())
if spec.get('transaction') != 'i2c-rdid':
    raise ValueError('The physical gateway only supports the verified JEDEC ID transaction')
sources, report = partition.compile_pair(spec)
for e, src in enumerate(sources):
    p = pexasm.assemble(src)
    frame(0x80 | (e << 4), 0, *(b for w in p.words for b in (w >> 8, w & 255)))
    for k, v in dict(p.config, CLKDIV_INT=report['dividers'][e]).items():
        write(R.eng(e, getattr(R, 'E_'+k)), v)
write(R.PIN_OD, 3)
write(R.PIN_FILT0, 15)
write(R.eng(0, R.E_TXFIFO), 0x52)
write(R.PIN_OWNER2, 3 << 12)
write(R.PIN_OWNER3, 3 | (3 << 6))
write(R.CTRL, 3)
for e in (1, 0):
    write(R.eng(e, R.E_DBG), 0)
write(R.PIN_OWNER0, 0x12)
