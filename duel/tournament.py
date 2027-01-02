"""Model replay and exact comparison with fresh or archived RTL/gate traces."""
from pathlib import Path
import sys
import json
from pexasm import assemble

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base.parent/'draw/concurrency'))
from compare import score, programs as original
from bound.check import program
from helpers import install, owner
from pexsim import Chip


def programs(name):
    if name == 'bound':
        return [program()]
    if name == 'rival':
        return [assemble((base/'rival/rival.pex').read_text())]
    return original(name)


def run(name, d):
    c = Chip(has_codec=[False, True], has_crc=[True, False])
    images = programs(name)
    for i, image in enumerate(images):
        install(c, i, image)
    owner(c, 13, 2)
    owner(c, 14, 3 if len(images)==2 else 2)
    starts = ([24,64], [24+d,80])
    trace = []
    for t in range(100):
        pins = sum(4<<i for i, lane in enumerate(starts) if any(s<=t<s+7 for s in lane))
        trace.append(c.step(uio_in=pins)['uo_out']>>2)
    initial = score(trace[:60], ([24], [24+d]))
    recovery = score(trace[60:], ([4], [20]))
    hits = tuple(sum(c[t] for t in range(1,7)) for c in (initial,recovery))
    return dict(offset=d, trace=trace), hits


if __name__ == '__main__':
    if not __debug__:
        sys.exit('Assertions required')
    for name, target in [('dispatch',28), ('rival',40), ('bound',42), ('dedicated',42)]:
        rows, counts = zip(*(run(name,d) for d in range(-10,11)))
        initial, recovery = map(sum,zip(*counts))
        print(name, [len(i.words) for i in programs(name)],
              f'initial {initial}/42, recovery {recovery}/42')
        assert (initial,recovery)==(target,42)
        if name in ('rival','bound'):
            for folder in sys.argv[1:] or [base/'records']:
                assert list(rows)==json.loads((Path(folder)/(name+'.json')).read_text()), name
