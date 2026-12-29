"""PEX transaction compiler. All capacities are measured after assembly."""
from pathlib import Path
import pexasm

HERE = Path(__file__).parent


def gateway():
    target = (HERE.parent / 'firmware/i2c_target.pex').read_text()
    # Route only complete writes. Ask for exactly one return word per read.
    for old, new in [('push  block', 'push  block chain'),
                     ('pull  block        side 0', 'mov isr, !null side 0\n        push block chain side 0\n        pull block side 0')]:
        if target.count(old) != 1:
            raise ValueError('I2C template changed')
        target = target.replace(old, new)
    return target, (HERE / 'rdid.pex').read_text()
