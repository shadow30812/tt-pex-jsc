"""Exercise two isolated blocks of the assembled Ethernet responder on the cycle model.

These are register-level checks. Use bench.rtl_eth_variable for whole frames.
Run from the root with PYTHONPATH=sw:sw/tests python3 tools/check_eth_variable.py.
"""
import random
import zlib

from helpers import go, install
from host.pex_eth_variable import variable_pair
from pexsim import Chip
from pexsim.crc import bitrev


def entry(engine, fw, label, **regs):
    c = Chip(n_engines=2, imem_depth=64, fifo_depth=4,
             has_codec=[False, True], has_crc=[True, False])
    install(c, engine, fw, start=False, PC=fw.labels[label], **regs)
    go(c, engine)
    return c


def lengths(line):
    c = entry(1, line, 'budget')
    c.step()
    c.step()
    budget = c.engines[1].y
    assert budget == 1518 - 16
    for tail in range(budget + 1):
        # The first 16 bytes precede the byte loop. Its Y counts down once
        # per received byte including FCS, before checking the residual bits.
        c = entry(1, line, 'len', Y=budget-tail)
        e = c.engines[1]
        for _ in range(12):
            c.step()
            if e.pc == line.labels['finish']:
                break
        assert e.pc == line.labels['finish']
        size = 16 + tail
        # A valid result drives the zero-fill loop once per byte after
        # the 14-byte header and two-byte token. The last four bytes are FCS.
        assert e.y == (size - 21 if size >= 64 else 0), (size, e.y)
    return budget + 1


def checksums(check):
    # PEX exposes only the low 16 result bits. The feedback trick is affine
    # over GF(2), so exercise zero and each basis bit of a 32-bit state.
    # Also use all ones and independently generated payload checksums.
    rng = random.Random(0x88b6)
    states = [0, 0xffffffff] + [1 << i for i in range(32)]
    states += [zlib.crc32(rng.randbytes(i)) for i in (60, 61, 256, 777, 1514)]
    for fcs in states:
        c = entry(0, check, 'fcs')
        e = c.engines[0]
        e.crc.R = bitrev(fcs ^ 0xffffffff, 32)
        for _ in range(40):
            c.step()
            if e.pc == check.labels['start']:
                break
        assert e.pc == check.labels['start']
        assert list(c.engines[1].tx.q) == [fcs & 0xffff, fcs >> 16], hex(fcs)
    return len(states)


if __name__ == '__main__':
    validator, wire = variable_pair()
    assert max(len(fw.words) for fw in (validator, wire)) <= 64
    print(lengths(wire), 'length states and', checksums(validator), 'FCS states passed')
