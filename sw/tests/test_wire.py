from pathlib import Path
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from partition import compile_pair
from wire.model import run

SPEC = json.loads((ROOT/'sw/partition/examples/wire.json').read_text())


@pytest.mark.parametrize('args',[
    {}, dict(command='a',width=1,order='msb',check_xor=None,retry=0,timeout=12,half=3),
    dict(command='0edc1',width=8,order='msb',check_xor=85,half=5),
    dict(command='001defg0',width=3,order='lsb',check_xor=0,half=6),
    dict(command='abcdefgh',width=8,order='lsb',check_xor=None,half=8,deadline_cycles=1024),
    dict(command='1010hgfedcba101',width=8,order='lsb',check_xor=255,half=8,timeout=63,deadline_cycles=1000),
    dict(command='h',width=1,order='msb',check_xor=1,half=3,timeout=12,retry=1),
])
def test_wire(args):
    spec = dict(SPEC,**args)
    sources, report = compile_pair(spec)
    assert sources[0] == (ROOT/'challenge/packet/controller.pex').read_text()
    assert max(report['words']) <= 64
    assert run(spec)[4] == 253


@pytest.mark.parametrize('args', [
    dict(extra=None),dict(command='010'),dict(command='a1b'),dict(command='aa'),
    dict(command='acf'),dict(command='hge'),dict(command='1'*15+'a'),
    dict(width=9),dict(retry=True),dict(timeout=64),dict(check_xor=128),
    dict(order='hi'),dict(result_xor=256),dict(half=2),dict(deadline_cycles=496)])
def test_refusal(args):
    with pytest.raises(ValueError):
        compile_pair(dict(SPEC,**args))
