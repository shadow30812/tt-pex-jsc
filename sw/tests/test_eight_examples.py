"""Check all demo programs against external pin traces. Scale slow dividers in the model."""
import pytest
from helpers import firmware, install, owner
from pexsim import Chip, regs as R
from host.pex_examples import EXAMPLES, FRACTIONS_50, OPEN_DRAIN, dshot_word, lin_pid, mdio_write, swd_idcode
from bench.example_pins import check


@pytest.mark.parametrize('name,respond', [(name, True) for name in EXAMPLES] +
                         [('onewire', False), ('cec', False)])
def test_example(name, respond):
    div, count, words = EXAMPLES[name]
    div = min(12, div)
    mask = (1 << count)-1
    od = name in OPEN_DRAIN
    c = Chip()
    fw = firmware(name)
    assert len(fw.words) <= 64 and len(words) <= 4
    frac = FRACTIONS_50.get(name, 0)
    install(c, 0, fw, CLKDIV_INT=div, CLKDIV_FRAC=frac)
    if od:
        c.write_reg(R.GLOBAL['PIN_OD'], 1)
        for _ in range(4*div):
            c.step(0, 255)
    for i in range(count):
        owner(c, i, 2)
    for w in words:
        c.write_reg(R.eng(0, 'TXFIFO'), w)
    edges = []
    first = None
    clocks = 0
    reply = [1,0,0] + [(0x2ba01477 >> i) & 1 for i in range(32)]
    reply.append(sum(reply[3:]) % 2)
    for t in range(1000*div):
        # A peripheral holds the wire low only inside the response window.
        ack = False
        if first is not None and respond:
            a, b = (106,130) if name == 'onewire' else (264,276)
            ack = a*div <= t-first < b*div
        if name == 'swd' and 145 <= clocks < 181:
            ack = not reply[clocks-145]
        pads = c.step(0, 254 if ack else 255)
        oe, out = pads['uio_oe'], pads['uio_out']
        assert not oe & ~mask
        if od:
            assert not out & 1
        v = (out & oe & mask) | (int(od) & ~oe)
        if edges and v & 2 and not edges[-1][1] & 2:
            clocks += 1
            if name == 'swd' and 145 <= clocks <= 182:
                assert not oe & 1
        if not edges or v != edges[-1][1]:
            edges.append((t, v))
            if od and not v and first is None:
                first = t
        if c.engines[0].halted and t > div*2:
            break
    else:
        pytest.fail('program never halted')
    assert not c.engines[0].trapped
    if od:
        assert c.irq_flags & 3 == (1 if respond else 2)
    if name == 'onewire':
        assert (len(edges) == 35 if respond else len(edges) == 3)
    if name == 'swd':
        assert swd_idcode(c.engines[0].rxfifo) == 0x2ba01477
    check(name, edges, div + frac/256)


def test_host_fields():
    for i in range(64):
        b = [(i >> k) & 1 for k in range(6)]
        assert lin_pid(i) == i | (b[0]^b[1]^b[2]^b[4]) << 6 | (1^b[1]^b[3]^b[4]^b[5]) << 7
    for fn, args in [(mdio_write, (0,32,0)), (dshot_word, (2048,)), (lin_pid, (-1,))]:
        with pytest.raises(ValueError):
            fn(*args)


def test_swd_rejects_bad_ack_and_parity():
    with pytest.raises(ValueError, match='OK'):
        swd_idcode([2 << 13, 0, 0, 0])
    with pytest.raises(ValueError, match='parity'):
        swd_idcode([1 << 13, 1, 0, 0])
