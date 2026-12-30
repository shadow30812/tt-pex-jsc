"""Local 40 MHz digital Ethernet responder with a runtime two-, four- or six-byte payload."""
from zlib import crc32
import pexasm

REQUEST = bytes.fromhex('020002000200 060006000600 88b5')
REPLY = bytes.fromhex('060006000600 020002000200 88b6')


def echo_sources(payload_bytes=4):
    if type(payload_bytes) is not int or payload_bytes not in (2, 4, 6):
        raise ValueError('payload must be 2, 4 or 6 bytes')
    words = payload_bytes // 2
    padding = 23 - words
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
    for _ in range(words):
        check += ['out isr, 16, crc','push chain']
    check += [f'set y, {padding-1}', 'pad: out x, 16, crc', 'jmp !x, zero',
              'set pins, 0', 'zero: jmp y--, pad']
    for half in (delta & 65535, delta >> 16):
        check += ['out x, 16, crc', f'ldy {half>>8}', f'ldy {half&255}',
                  'xor x, y','mov isr, x','push chain']
    check += ['crc check','jmpf flag, done','set pins, 0 [3]',
              'done: irq set 4','irq take 6','jmp start']
    # Prefetch one word into E1's ISR for the six-byte profile. This
    # makes room for the last FCS half before E0 posts its verdict.
    # On rejection only the words still in the FIFO need draining. The completion flag keeps
    # the virtual verdict stable until E1 has sampled it.
    prefetch = 'out isr, 16\n' if words == 3 else ''
    emit = ('mov osr, isr\nout codec, 16\n' if prefetch else '') + 'out codec, 16\n' * min(words, 2)
    # X keeps the verified D555 preamble word. One LDX turns it into
    # 5555 for TX. A missing word or extra bit clears X permanently for
    # this request. Keep the E0 input count fixed even when RX has ended.
    line = f'''.program echo
.config in_shift=right out_shift=right jmp_pin=19 autopull=1 pull_thresh=16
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
jmpf flag, short
forward: push chain
jmp y--, body
in codec, 1
jmpf flag, ended
set x, 0
ended:
{prefetch}irq take 4
jmp !x, reject
jmpf pin, reply
reject: set y, {min(words, 2)+1}
drain: out null, 16
jmp y--, drain
irq set 6
jmp start
short: set x, 0
jmp forward
reply: irq set 6
set y, 24
gap: jmp y--, gap [15]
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
{emit}set y, {padding-1}
pad: mov osr, null
out codec, 16
jmp y--, pad
out codec, 16
out codec, 16
codec eop
wait 1 event txidle
'''
    return '\n'.join(check)+'\n', line


def echo_pair(payload_bytes=4):
    pair = [pexasm.assemble(s) for s in echo_sources(payload_bytes)]
    pair[0].config.update(CRC_CFG=0xff, CRC_POLY_LO=0x1db7, CRC_POLY_HI=0x04c1,
                          CRC_RESID_LO=0xdd7b, CRC_RESID_HI=0xc704)
    return pair
