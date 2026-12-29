import pytest
import pexasm
from partition import compile_pair, schedule


@pytest.mark.parametrize('kind', ['spi', 'uart'])
def test_balanced(kind):
    spec = dict(transaction=kind, hex='a55a'*8, deadline_cycles=1000)
    sources, info = compile_pair(spec)
    assert info['words'] == [len(pexasm.assemble(s).words) for s in sources]
    assert 0 < info['inline'] < 16 and info['peak'] == 4
    assert max(info['words']) < 40
    assert info['feasible'] > 1
    with pytest.raises(ValueError, match='cycles'):
        compile_pair(dict(spec, deadline_cycles=20))
    with pytest.raises(ValueError, match='IMEM'):
        compile_pair(dict(spec, hex='fe'*30))


def test_schedule():
    for n in range(1, 26):
        for k in range(1, min(n, 16)+1):
            for mode in ('spi', 'uart'):
                result = schedule(n, k, mode)
                assert 1 <= result['peak'] <= 4
                assert result['empty_waits'] <= 2


def test_endpoints():
    for size in (4, 8):
        spec = dict(transaction='usb-status', hex='1201000200000008'[:2*size], deadline_cycles=13)
        _, report = compile_pair(spec)
        assert report['words'] == [6+size*3//2, 63]
        with pytest.raises(ValueError, match='budget'):
            compile_pair(dict(spec, deadline_cycles=12))
    _, info = compile_pair(dict(transaction='i2c-rdid', deadline_cycles=100000))
    assert info['words'] == [63, 33]
    with pytest.raises(ValueError, match='unsupported'):
        compile_pair(dict(transaction='i2c-rdid', opcode=6, deadline_cycles=100000))


def test_register_formats():
    for framing, width in [('msb-read', 7), ('read-03', 8)]:
        for bits in range(1, width+1):
            for dummy in range(9):
                spec = dict(transaction='i2c-registers', address_bits=bits,
                            framing=framing, dummy_clocks=dummy,
                            max_sck_hz=123456, deadline_cycles=200000)
                _, report = compile_pair(spec)
                assert report['address_count'] == 2**bits
                assert report['simulation_only'] and max(report['words']) <= 64
                divider = report['dividers'][1]
                assert 12500000/divider <= 123456 < 12500000/(divider-1)
                with pytest.raises(ValueError, match='budget'):
                    compile_pair(dict(spec, deadline_cycles=report['bound_cycles']-1))


def test_register_rejection():
    spec = dict(transaction='i2c-registers', address_bits=5, framing='msb-read',
                max_sck_hz=125000, deadline_cycles=12000)
    for key, value in [('address_bits', 8), ('address_bits', True), ('dummy_clocks', 9),
                       ('dummy_clocks', -1), ('max_sck_hz', 0), ('max_sck_hz', 250001),
                       ('framing', 'write'), ('opcode', 6), ('hex', 'ff')]:
        with pytest.raises(ValueError, match=key):
            compile_pair({**spec, key: value})
