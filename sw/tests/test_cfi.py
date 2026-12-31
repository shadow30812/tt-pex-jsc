import pytest
from partition import compile_pair

BASE=dict(transaction='i2c-cfi',window_bits=5,spi_divider=100,deadline_cycles=125000)


@pytest.mark.parametrize('budget,location,words', [(125000,'reader',[62,32]),(121050,'target',[63,29])])
def test_alignment(budget,location,words):
    (target,reader),r=compile_pair(dict(BASE,deadline_cycles=budget))
    assert r['placement']==location and r['words']==words
    assert ('out null, 8 side 0' in target)==(location=='target')
    assert reader.count('ldx 159 side 2')==1 and r['bound_cycles']<=budget


@pytest.mark.parametrize('change',[dict(deadline_cycles=121049),dict(window_bits=7),
                                    dict(window_bits=True),dict(spi_divider=49),dict(opcode=3)])
def test_no_unsafe_fallback(change):
    with pytest.raises(ValueError):
        compile_pair(dict(BASE,**change))
