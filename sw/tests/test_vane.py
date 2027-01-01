import pytest
from partition import compile_pair, gateway


def compile_with(**updates):
    return compile_pair(dict(dict(transaction='vane', deadline_cycles=640,
                                  tag_bits=3, tag=5), **updates))


def test_vane_schedules():
    for half in range(3, 7):
        (e0, e1), r = compile_with(min_half=half)
        assert e0 == gateway()[0]
        assert r['half'] == half and r['bound_cycles'] == 76*half+166
        assert r['words'][0] == 63 and r['words'][1] <= 64
    assert compile_with(objective='slowest')[1]['half'] == 6
    assert compile_with(deadline_cycles=395)[1]['half'] == 3


@pytest.mark.parametrize('change', [
    dict(tag=True), dict(tag=8), dict(tag_bits=8), dict(deadline_cycles=394),
    dict(min_half=7), dict(max_half=9), dict(min_half=2), dict(objective='any'),
    dict(unchecked=True), dict(tag_bits=0), dict(deadline_cycles='640')])
def test_vane_refusal(change):
    with pytest.raises(ValueError):
        compile_with(**change)
