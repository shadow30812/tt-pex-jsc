"""Local 40 MHz digital Ethernet responder with a runtime four-byte payload."""
from zlib import crc32
import pexasm

REQUEST = bytes.fromhex('020002000200 060006000600 88b5')
REPLY = bytes.fromhex('060006000600 020002000200 88b6')


def echo_sources():
    # The two equal-length frames differ only in a constant header. The
    # same CRC-32 difference therefore applies for every echoed payload.
    delta = crc32(REQUEST+bytes(46)) ^ crc32(REPLY+bytes(46))
    check = ['.program validator',
             '.config out_shift=right autopull=1 pull_thresh=16 set_base=19 set_count=1',
             'start: crc init', 'set pins, 1']
    for i in range(7):
        word = int.from_bytes(REQUEST[2*i:2*i+2], 'little')
        if i in (0,3):
            check.append(f'set y, {word}')
        if i == 6:
            check += [f'ldy {word>>8}', f'ldy {word&255}']
        check += ['out x, 16, crc', f'jmpf x!=y, bad{i}', f'jmp ok{i}',
                  f'bad{i}: set pins, 0', f'ok{i}:']
    for _ in range(2):
        check += ['out isr, 16, crc','push chain']
    check += ['set y, 20', 'pad: out x, 16, crc', 'jmp !x, zero',
              'set pins, 0', 'zero: jmp y--, pad']
    for half in (delta & 65535, delta >> 16):
        check += ['out x, 16, crc', f'ldy {half>>8}', f'ldy {half&255}',
                  'xor x, y','mov isr, x','push chain']
    check += ['crc check','jmpf flag, done','set pins, 0 [3]',
              'done: irq set 4','irq take 6','jmp start']
    # E1 drains all four words on rejection. The completion flag keeps
    # the virtual verdict stable until E1 has sampled it.
    line = '''.program echo
.config in_shift=right out_shift=right jmp_pin=19
start: codec hunt
set y, 3
pre: in codec, 16
jmp y--, pre
mov x, isr
ldy 0xd5
ldy 0x55
jmpf x!=y, start
set y, 31
body: in codec, 16
push chain
jmp y--, body
codec rxoff
irq take 4
jmpf pin, reply
set y, 3
drain: pull
jmp y--, drain
irq set 6
jmp start
reply: irq set 6
set y, 24
gap: jmp y--, gap [15]
ldx 0x55
ldx 0x55
set y, 2
lead: mov osr, x
out codec, 16
jmp y--, lead
ldx 0xd5
mov osr, ><x
out codec, 16
set x, 6
set y, 2
dst: mov osr, x
out codec, 16
jmp y--, dst
set x, 2
set y, 2
src: mov osr, x
out codec, 16
jmp y--, src
ldx 0xb6
ldx 0x88
mov osr, x
out codec, 16
pull
out codec, 16
pull
out codec, 16
set y, 20
pad: mov osr, null
out codec, 16
jmp y--, pad
pull
out codec, 16
pull
out codec, 16
codec eop
wait 1 event txidle
'''
    return '\n'.join(check)+'\n', line


def echo_pair():
    pair = [pexasm.assemble(s) for s in echo_sources()]
    pair[0].config.update(CRC_CFG=0xff, CRC_POLY_LO=0x1db7, CRC_POLY_HI=0x04c1,
                          CRC_RESID_LO=0xdd7b, CRC_RESID_HI=0xc704)
    return pair
