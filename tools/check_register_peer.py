"""Pin-level cycle model sweep. E0 is replaced by selector/token stimuli."""
from partition import compile_pair
from pexsim import Chip
import pexasm
from helpers import install, owner, run

def exercise(fmt, width, dummy):
    pair, report = compile_pair(dict(transaction='i2c-registers', address_bits=width,
        framing=fmt, dummy_clocks=dummy, **({'page':0x12ab} if fmt=='fast-0b' else {}), max_sck_hz=250000, deadline_cycles=100000))
    chip = Chip()
    install(chip, 1, pexasm.assemble(pair[1]), CLKDIV_INT=4)
    for p in (14, 15, 17):
        owner(chip, p, 3)
    run(chip, 24)
    end = 2**width - 1
    for addr, value in [(None,None), (end,0xff), (None,None), (0,0x96), (None,0x69)]:
        if addr is not None:
            assert chip.engines[1].tx.host_push(addr)
        assert chip.engines[1].tx.host_push(0xffff)
        expected = 1 if addr is None else addr
        header = (0x80 | expected) if fmt == 'msb-read' else (0x300 | expected)
        header_length = 8 if fmt == 'msb-read' else 16
        if fmt == 'fast-0b':
            header, header_length = 0x0b12ab00 | expected, 32
        rise = -16
        prev = 16
        selects = count = cmd = miso = 0
        for tick in range(1000):
            pads = chip.step(miso << 4, 255)['uo_out']
            if prev & 16 and not pads & 16:
                selects += 1
            if pads & 8 and not prev & 8:
                assert tick - rise >= 16, (fmt, width, dummy, count, tick - rise)
                rise = tick
                assert not pads & 16
                if count < header_length:
                    cmd = cmd*2 + ((pads >> 6) & 1)
                count += 1
            if prev & 8 and not pads & 8:
                b = count - header_length - dummy
                if 0 <= b < 8:
                    miso = (value >> (7-b)) & 1
            prev = pads
            if chip.engines[0].tx.q:
                break
        else:
            raise AssertionError('stalled')
        reply = chip.engines[0].tx.pop()
        assert pads & 16 and not pads & 8
        if value is None:
            assert reply == 65535 and not count and not selects
        else:
            assert (reply, count, cmd, selects) == (value<<8, header_length+dummy+8, header, 1), (fmt,width,dummy,addr,value,reply,cmd)
        assert tick <= 4*(40+4*count)
        assert not chip.engines[1].tx.q

for fmt, maximum in [('msb-read',7),('read-03',8)]:
    for width in range(1,maximum+1):
        for dummy in range(9):
            exercise(fmt,width,dummy)
for width in range(1,9):
    exercise('fast-0b',width,8)
print('143 E1 configurations passed, 715 tokens, accelerated divider 4')
