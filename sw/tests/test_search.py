"""Resource tradeoffs and timing of the experimental SPI optimizer."""
import pytest
import pexasm
from partition.search import optimize
from bench.memories import nor, eeprom


@pytest.mark.parametrize('n', range(1,49))
def test_search(n):
    data = bytes(range(n))
    sources,plan = optimize(data,2000,checksum=True)
    assert plan['words'] == [len(pexasm.assemble(s).words) if s else 0 for s in sources]
    assert max(plan['words']) <= 64
    assert plan['cost'] in plan['frontier']
    assert plan['cost']['engines'] == (1 if n <= 14 else 2)
    assert plan['bound_cycles'] <= 2000
    for a in plan['frontier']:
        for b in plan['frontier']:
            if a != b:
                assert any(a[k] < b[k] for k in a)


def test_objectives():
    data = bytes(range(16))
    _,small = optimize(data,600,objective='max_words')
    _,single = optimize(data,600)
    _,fast = optimize(data,600,objective='cycles')
    assert small['cost']['max_words'] < single['cost']['max_words']
    assert fast['bound_cycles'] < single['bound_cycles']
    _,tight = optimize(data,fast['bound_cycles'])
    assert tight['cost']['engines'] == 2
    with pytest.raises(ValueError,match='deadline'):
        optimize(data,fast['bound_cycles']-1)


def test_compression():
    for block in (b'abc',b'ab',b'x'):
        _,plan = optimize(block*16,2000)
        assert plan['repeats'] > 1
        assert plan['words'][0] == 0
    for args in [(b'',30),(b'X',True),(b'a'*49,2000)]:
        with pytest.raises(ValueError):
            optimize(*args)


def test_target_sizes():
    for factory in (eeprom,nor):
        assert all(len(pexasm.assemble(s).words) <= 64 for s in factory())
