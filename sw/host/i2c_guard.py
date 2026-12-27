"""Build the optional pre-START line check from the existing I²C writer."""
from pathlib import Path
import pexasm

# Keep the original address byte in OSR. Sample SDA and SCL twice and
# refuse to drive START if either sample sees a low line. IRQ 2 requires
# host recovery (clear the FIFO and flag, restart, then enqueue a new frame).
CHECK = """
        set y, 3
        mov isr, null
        in pins, 2
        mov x, isr
        jmpf x!=y, busy
        mov isr, null
        in pins, 2
        mov x, isr
        jmpf x!=y, busy
"""


def guarded_writer():
    path = Path(__file__).resolve().parents[1] / "firmware/i2c_write.pex"
    source = path.read_text()
    marker = "top:    pull  block"
    if source.count(marker) != 1:
        raise ValueError("expected one address pull")
    pos = source.index("\n", source.index(marker))
    source = source[:pos] + CHECK + source[pos:] + "\nbusy: irq set 2\n      halt\n"
    return pexasm.assemble(source.replace(".config ", ".config in_shift=left ", 1))
