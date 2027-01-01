"""Opt-in 16-bit SPI placement, with the old byte default preserved."""
import binascii
import pytest
import pexasm
from partition import compile_pair
from helpers import run
from helpers import owner, install
from pexsim import Chip


def compile_spi(payload, budget=2000, **opts):
    return compile_pair(dict(transaction='spi',hex=payload.hex(),
                             deadline_cycles=budget,packing='pairs',**opts))


def test_old_results_and_overflow():
    payload = bytes(range(32))
    with pytest.raises(ValueError,match='IMEM'):
        compile_pair(dict(transaction='spi',hex=payload.hex(),deadline_cycles=1200))
    _, plan = compile_spi(payload,1200)
    assert plan['bound_cycles'] <= 1200
    assert max(plan['words']) <= 64
    with pytest.raises(ValueError,match='cycles'):
        compile_spi(payload,100)


@pytest.mark.parametrize('opts',[dict(transaction='uart'),dict(packing=True),
                                 dict(runtime_bytes=2),dict(packing=None)])
def test_unsupported(opts):
    with pytest.raises(ValueError):
        compile_pair(dict(dict(transaction='spi',hex='abcd',packing='pairs',
                               deadline_cycles=200),**opts))


@pytest.mark.parametrize('length',range(2,49))
def test_pins(length):
    data = bytes((i*71 + length*53) % 256 for i in range(length))
    pair,plan = compile_spi(data)
    chip = Chip(has_codec=[False,True], has_crc=[True,False])
    for e,source in enumerate(pair):
        install(chip,e,pexasm.assemble(source),CLKDIV_INT=1)
    for pin in (14,15,16):
        owner(chip,pin,3)
    run(chip,40,2,255)
    bits = []
    peak = 0
    prev = 2
    active = False
    for t in range(plan['bound_cycles']+1):
        sample = chip.step(10,255)['uo_out'] >> 3 & 7
        peak = max(peak,len(chip.engines[1].tx))
        if sample & 1 and not prev & 1:
            assert not sample & 2
            bits.append(str(sample>>2))
        if not sample & 2:
            active = True
        elif active:
            break
        prev = sample
    else:
        pytest.fail('deadline')
    assert ''.join(bits) == ''.join(f'{x:08b}' for x in data)
    assert peak == plan['peak'] <= 4
    assert t+2 == plan['bound_cycles']


def test_crc_and_odd():
    payload = b'abc'
    crc = binascii.crc_hqx(payload,0xffff).to_bytes(2,'big')
    assert compile_spi(payload,checksum='crc16-ccitt') == compile_spi(payload+crc)
    assert compile_spi(payload)[1]['inline'] == 1
    with pytest.raises(ValueError):
        compile_spi(b'X')
