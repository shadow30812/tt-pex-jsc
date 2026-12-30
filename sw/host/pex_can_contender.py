"""Compile a standard classic CAN data frame for an autonomous GPIO contender."""
import pexasm


def image(identifier, byte):
    if type(byte) is not int or not 0 <= byte < 256:
        raise ValueError('one byte required')
    return pexasm.assemble(sources(identifier, bytes([byte]), single=True)[0])


def stuffed_frame(identifier, data):
    """Return the stuffed bits through CRC and arbitration split point."""
    if type(identifier) is not int or not 0 <= identifier < 2048:
        raise ValueError('standard CAN identifier required')
    if not isinstance(data, bytes) or len(data) > 8:
        raise ValueError('classic CAN needs 0..8 bytes')
    raw = '0' + format(identifier, '011b') + '000' + format(len(data), '04b')
    raw += ''.join(format(b, '08b') for b in data)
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
    return wire, split


def sources(identifier, data, single=False):
    """Return the one-engine legacy image or a retry-aligned two-engine pair."""
    wire, split = stuffed_frame(identifier, data)
    chunks = [wire[:split], wire[split:split+16], wire[split+16:]]
    if single and not all(1 <= len(c) <= 16 for c in chunks):
        raise ValueError('stuffed frame exceeds three chunks')

    def load(chunk):
        word = int(chunk.ljust(16, '0'), 2)
        return f'ldy {word >> 8}\nldy {word & 255}\nmov osr, y\nset x, {len(chunk)-1}'

    if single:
        extra = ''
        more = 'more: jmp body [3]'
        body = f'''{load(chunks[1])}
nop
body: out pins, 1 [15]
jmp x--, more [4]
{load(chunks[2])}
tail: out pins, 1 [15]
jmp x--, tail [8]
'''
    else:
        # E1 repeats whole frame bodies. E0 never pops on arbitration loss.
        # Each completed body consumes ceil(n/16) words, even on a bad ACK.
        # A fresh pull discards final padding before the next attempt.
        extra = ' autopull=1 pull_thresh=16'
        more = ''
        bits = wire[split:]
        feeder = ['.program can_body', '.config clkdiv_int=1', 'repeat:']
        for i in range(0, len(bits), 16):
            value = int(bits[i:i+16].ljust(16, '0'), 2)
            feeder += [f'ldx {value>>8}', f'ldx {value&255}', 'mov isr, x', 'push chain']
        feeder.append('jmp repeat')
        body = f'''pull [2]
set x, 0
ldx {len(bits)-1}
body: out pins, 1 [15]
jmp x--, body [8]
'''
    src = f'''.program contender
.config jmp_pin=3 in_base=3 set_base=0 set_count=1 out_base=0 out_count=1 out_shift=left clkdiv_int=2{extra}
set pins, 1
set pindirs, 1
idle: wait 1 pin 0
set x, 29
quiet: jmpf pin, recessive [5]
jmp idle
recessive: jmp x--, quiet [6]
{load(chunks[0])}
jmpf pin, arb
jmp idle
arb: out y, 1
mov pins, y [13]
jmpf pin, high
jmpf !y, next
jmp lost
high: nop
next: jmp x--, again [3]
{body}set pins, 1 [13]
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
{more}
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
    if single:
        return (src,)
    return (src, '\n'.join(feeder)+'\n'), dict(
        bound_cycles=50*(len(wire)+10), origin='winning SOF to EOF with ACK, no faults',
        peak=4, period_ps=20000, dividers=[2, 1], roles=['arbitration and wire', 'stuffed body'],
        body_bits=len(bits), body_words=(len(bits)+15)//16)
