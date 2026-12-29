"""Compile a short classic CAN data frame for an autonomous GPIO contender."""
import pexasm


def image(identifier, byte):
    if not 0 <= identifier < 2048 or not 0 <= byte < 256:
        raise ValueError('standard identifier and one byte required')
    # SOF, identifier, RTR, IDE, r0, DLC=1, payload. CRC and stuffing are
    # compile-time here. The test independently decodes the bus.
    raw = '0' + format(identifier, '011b') + '0000001' + format(byte, '08b')
    crc = 0
    for bit in raw:
        feedback = int(bit) ^ (crc >> 14)
        crc = ((crc << 1) & 32767) ^ (0x4599 if feedback else 0)
    wire = ''
    for index, bit in enumerate(raw + format(crc, '015b')):
        wire += bit
        if wire.endswith(bit*5):
            wire += '0' if bit == '1' else '1'
        if index == 12:
            split = len(wire)
    chunks = [wire[:split], wire[split:split+16], wire[split+16:]]
    if not all(1 <= len(c) <= 16 for c in chunks):
        raise ValueError('stuffed frame exceeds three chunks')

    def load(chunk):
        word = int(chunk.ljust(16, '0'), 2)
        return f'ldy {word >> 8}\nldy {word & 255}\nmov osr, y\nset x, {len(chunk)-1}'

    src = f'''.program contender
.config jmp_pin=3 in_base=3 set_base=0 set_count=1 out_base=0 out_count=1 out_shift=left clkdiv_int=2
set pins, 1
set pindirs, 1
idle: wait 1 pin 0
set x, 12
quiet: jmpf pin, recessive [11]
jmp idle
recessive: jmp x--, quiet [12]
{load(chunks[0])}
arb: out y, 1
mov pins, y [13]
jmpf pin, high
jmpf !y, next
jmp lost
high: nop
next: jmp x--, again [3]
{load(chunks[1])}
nop
body: out pins, 1 [15]
jmp x--, more [4]
{load(chunks[2])}
tail: out pins, 1 [15]
jmp x--, tail [8]
set pins, 1 [13]
jmpf pin, delimiter
jmp form
delimiter: nop [11]
nop [11]
jmpf pin, missing
set x, 7 [11]
nop [11]
finish: jmpf pin, good [11]
jmp form
good: jmp x--, finish [12]
irq set 0
halt
again: jmp arb [3]
more: jmp body [3]
lost: irq set 1
jmp idle
form: irq set 3
jmp idle
missing: irq set 2 [9]
set pins, 0 [11]
set x, 5 [11]
err: nop [7]
jmp x--, err [12]
set pins, 1
jmp idle
'''
    return pexasm.assemble(src)
