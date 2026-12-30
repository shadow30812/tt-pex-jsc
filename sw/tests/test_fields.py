import json

import pexasm
import pytest
from partition import HERE, compile_pair
from partition.fields import profile


def example(name):
    return json.loads((HERE/'examples'/f'{name}.json').read_text())


@pytest.mark.parametrize('name', ['fields', 'fields-long', 'fields-short'])
def test_search(name):
    spec = example(name)
    pair, plan = compile_pair(spec)
    assert max(plan['words']) <= 64 and plan['peak'] <= 4
    assert plan['candidates'] == 2**sum('value' in f for f in spec['fields'])
    assert plan['field_cycles'] == sorted(plan['field_cycles'])
    for fill in (0xa55a, 65535):
        replay = profile([pexasm.assemble(s) for s in pair], spec['fields'], fill, 'checksum' in spec)
        assert replay == tuple(plan[k] for k in ('bound_cycles','peak','field_cycles','max_edge_spacing'))
    with pytest.raises(ValueError, match='budget'):
        compile_pair(dict(spec, deadline_cycles=1))


def test_constraints():
    spec = example('fields-short')
    for field in ({'bits': 0, 'value': 1}, {'bits': 17, 'input': True},
                  {'bits': True, 'value': 0}, {'bits': 3, 'value': 8},
                  {'bits': 5, 'input': True, 'value': 1}, {'bits': 1, 'by': 2},
                  {'bits': 1, 'input': 1}, {'bits': 4, 'input': True, 'by': -1}):
        with pytest.raises(ValueError):
            compile_pair(dict(spec, fields=[field]))
    with pytest.raises(ValueError, match='fifth'):
        compile_pair(dict(spec, fields=[{'bits': 1, 'input': True}]*5))
    spec['fields'][0]['by'] = 1
    with pytest.raises(ValueError, match='field 0'):
        compile_pair(spec)


def test_wide():
    spec = example('wide')
    _, plan = compile_pair(spec)
    assert plan['words'] == [64, 54]
    assert plan['address_count'] == 65536 and plan['peak'] == 4
    assert plan['bound_cycles'] == 10600
    for bad in [dict(max_sck_hz=0), dict(max_sck_hz=250001), dict(opcode=2),
                dict(deadline_cycles=10599), dict(max_sck_hz=249999)]:
        with pytest.raises(ValueError):
            compile_pair(dict(spec, **bad))


def test_edge_budget():
    spec = example('fields-short')
    _, report = compile_pair(dict(spec, max_edge_cycles=6))
    assert report['max_edge_spacing'] == 6
    with pytest.raises(ValueError, match='edge spacing'):
        compile_pair(dict(spec, max_edge_cycles=5))
