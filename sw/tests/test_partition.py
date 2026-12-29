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
