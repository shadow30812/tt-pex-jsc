"""Bounded RDID/CFI window. Never issue a memory-array command."""


def placements(target, bits, divider):
    if type(bits) is not int or bits not in range(2, 7):
        raise ValueError('window_bits must be 2..6')
    if type(divider) is not int or not 50 <= divider <= 500:
        raise ValueError('spi_divider must be 50..500')
    # The ACK sample is exactly one bit, allowing a direct zero branch.
    ack = 'shl   x, 15\n        jmpf  flag, rbyte'
    pull = 'pull block side 0'
    if target.count(ack) != 1 or target.count(pull) != 1:
        raise ValueError('I2C template changed')
    target = target.replace(ack, 'jmp !x, rbyte')
    for align in ('target', 'reader'):
        # A byte arrives in ISR[7:0]. Either shift it before PUSH or
        # consume the eight zeroes from OSR after PULL.
        i2c = target
        shift = 'mov x, isr side 2\nshl x, 8 side 2\nmov isr, x side 2'
        if align == 'target':
            i2c = target.replace(pull, pull+'\n        out null, 8 side 0')
            shift = ''
        reader = f""".program cfi
.side_set 2
.config ss_base=14 out_base=17 out_count=1 out_shift=left in_base=9 in_shift=left
mov y, !null side 2
idle: pull block side 2
mov x, osr side 2
shr x, 8 side 2
jmp !x, select side 2
mov x, y side 2
shr x, {bits} side 2
jmp !x, issue side 2
mov isr, !null side 2
jmp reply side 2
issue: ldx 159 side 2
ldx 0 side 2
mov osr, x side 2
set x, 7 side 0
cmd: out pins, 1 side 0 [1]
jmp x--, cmd side 1 [1]
mov osr, y side 0
mov x, y side 0
byte: mov isr, null side 0
set y, 7 side 0
sample: in pins, 1 side 1 [1]
jmp y--, sample side 0 [1]
jmp x--, byte side 0
mov y, osr side 2
{shift}
add y, 1 side 2
reply: push block chain side 2
jmp idle side 2
select: mov y, osr side 2
jmp idle side 2
"""
        yield (i2c, reader), dict(placement=align, dividers=[50, divider],
            peak=2, return_peak=1, window_bytes=1<<bits,
            origin='SCL fall after ACK, one selector and one read token',
            bound_cycles=(80+35*(1<<bits)+(3 if align=='reader' else 0))*divider+
                         (21 if align=='target' else 20)*50)
