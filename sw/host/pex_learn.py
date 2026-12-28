"""Infer a two-width active-low code from alternating edge records."""
from statistics import median
import pexasm


def learn(records):
    if len(records) % 2 or not 8 <= len(records) <= 32:
        raise ValueError('need 4 to 16 complete pulses')
    if any((state & 1) != i % 2 for i, (_, state) in enumerate(records)):
        raise ValueError('missing edge')
    times = [t for t, _ in records]
    widths = [(b-a) % 65536 for a,b in zip(times[::2],times[1::2])]
    cells = [(b-a) % 65536 for a,b in zip(times[::2],times[2::2])]
    cell = int(median(cells))
    order = sorted(widths)
    i = max(range(1,len(order)), key=lambda j:order[j]-order[j-1])
    mid = (order[i]+order[i-1])//2
    div = round(mid/12)
    if (div < 1 or order[i-1] >= 11*div or order[i] <= 14*div or
            any(abs(t-cell)>cell//10 for t in cells) or cell-max(widths)<5*div):
        raise ValueError('insufficient timing separation')
    key = int(''.join('1' if w < mid else '0' for w in widths), 2)
    source = f""".program learned
.config in_base=8 in_shift=left set_base=0 set_count=1
set pins, 0
.wrap_target
start: wait 1 pin 0
mov isr, null
set y, {len(widths)-1}
bit: wait 0 pin 0
nop [10]
in pins, 1
wait 1 pin 0
jmp y--, bit
mov x, isr
ldy {key>>8}
ldy {key&255}
jmpf x!=y, start
set pindirs, 1 [7]
set pindirs, 0
.wrap
"""
    return pexasm.assemble(source), div, key, cell
