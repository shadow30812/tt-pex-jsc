import pytest
from host.pex_learn import learn


def edges(widths, cell=5000):
    result = []
    for i,w in enumerate(widths):
        start = 64000+i*cell
        result.extend([(start%65536,0), ((start+w)%65536,1)])
    return result


def test_wrapped_pulse_train():
    fw, div, key, cell = learn(edges([1000, 3000, 3000, 1000]))
    assert (len(fw.words), div, key, cell) == (15, 167, 9, 5000)


@pytest.mark.parametrize('data', [
    edges([1000]*4), edges([1000,1100]*2), edges([1000,3000]*2)[:-1],
    edges([1000,3000]*2)[1:]+[(700,0)], edges([1000,3000]*2, 3200),
    edges([1000,3000]*9),
])
def test_reject_ambiguous_capture(data):
    with pytest.raises(ValueError):
        learn(data)
