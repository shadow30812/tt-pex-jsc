import json
from pathlib import Path
import subprocess
import sys

import pytest
import pexasm
from partition import compile_pair

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wire.certify import certify

EXAMPLE = ROOT / 'sw/partition/examples/wire.json'


def build(path, **kwargs):
    spec = dict(json.loads(EXAMPLE.read_text()), **kwargs)
    sources, report = compile_pair(spec)
    for n, src in enumerate(sources):
        prog = pexasm.assemble(src)
        obj = dict(words=prog.words, config=dict(prog.config, CLKDIV_INT=1))
        (path / f'e{n}.json').write_text(json.dumps(obj))
    (path / 'report.json').write_text(json.dumps(report))
    return spec


def test_standalone(tmp_path):
    build(tmp_path)
    result = subprocess.check_output([sys.executable, '-I', ROOT / 'wire/certify.py',
                                      tmp_path, '--spec', EXAMPLE])
    cert = json.loads(result)
    assert cert['paths']['retry_good'] == cert['bound_cycles'] == 439
    assert cert['paths']['timeout'] == 163


@pytest.mark.parametrize('half', range(3, 9))
@pytest.mark.parametrize('order', ['msb', 'lsb'])
@pytest.mark.parametrize('check', [None, 0])
def test_shapes(tmp_path, half, order, check):
    spec = build(tmp_path, half=half, order=order, width=8, check_xor=check,
                 command='1cde0' if half % 2 else 'h', result_xor=0,
                 timeout=12, retry=half % 2)
    cert = certify(tmp_path, spec)
    assert len(cert['paths']) == (2 + (check is not None)) * (1+half % 2) + 1


def test_mutations(tmp_path):
    spec = build(tmp_path)
    file = tmp_path / 'e1.json'
    original = file.read_text()
    # Counter, loop target, WAIT, timer delay, side-set, sample input,
    # BUSY dispatch, marker and return, FIFO, idle and an arbitrary jump.
    for pc, mask in [(9, 16), (11, 1), (14, 1), (13, 256), (10, 1024),
                     (20, 32), (16, 1), (52, 128), (55, 1), (50, 16),
                     (51, 1), (36, 1)]:
        obj = json.loads(original)
        obj['words'][pc] ^= mask
        file.write_text(json.dumps(obj))
        with pytest.raises(ValueError):
            certify(tmp_path)
    obj = json.loads(original)
    obj['words'][34] ^= 1  # legal result mask for a different declaration
    file.write_text(json.dumps(obj))
    with pytest.raises(ValueError, match='declaration'):
        certify(tmp_path, spec)
    file.write_text(original)
    for filename, key, index in [('e0', 'words', 24), ('e0', 'config', 'WRAP'),
                                 ('e1', 'config', 'SHIFTCTRL')]:
        f = tmp_path / (filename + '.json')
        saved = f.read_text()
        obj = json.loads(saved)
        obj[key][index] ^= 1
        f.write_text(json.dumps(obj))
        with pytest.raises(ValueError):
            certify(tmp_path)
        f.write_text(saved)
    for bound, deadline in [(438, 640), (439, 439)]:
        (tmp_path / 'report.json').write_text(json.dumps(dict(
            bound_cycles=bound, deadline_cycles=deadline)))
        with pytest.raises(ValueError):
            certify(tmp_path)
