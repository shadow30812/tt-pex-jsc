"""Recheck archived private-program outcomes without publishing answers."""
import json
from pathlib import Path

from select_tasks import draw
from transport import cases,check

here=Path(__file__).resolve().parent
def read(name):
    return json.loads((here/'records'/name).read_bytes())


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('enable assertions')
    names=draw(json.loads((here/'round.json').read_bytes()))
    attempts=read('submissions.json')
    for start in [1,4,7,10]:
        record=read(f'aligned-{start}.json')
        assert list(record)==list(map(str,range(start,start+3)))
        for key, captured in record.items():
            i=int(key)
            assert 0<attempts[key]['words']<=64
            for case,row in zip(cases(i),captured,strict=True):
                check(i,case,row['edges'],row['rx'])
            print(i,names[i-1],len(captured),'accepted','(corrected TX)' if i==3 else '')
    a,b=read('unaligned-rtl.json'),read('unaligned-gate.json')
    for key in ('4','5','6'):
        for c,r,g in zip(cases(int(key)),a[key],b[key],strict=True):
            for row in [r,g]:
                check(int(key),c,row['edges'],row['rx'])
            assert [[t-int(key=='5'),v] for t,v in r['edges']]==g['edges']
    print('Preserved the original one-cycle HT12E launch offset')
