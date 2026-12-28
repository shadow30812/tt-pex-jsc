"""Offline check of every Pi record, without relying on the probe's verdict."""
from pathlib import Path
import json
import sys

def check(path):
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    patterns = [('pattern',bytes.fromhex('0055a5ff813c')),('all_bytes',bytes(range(256))),
                ('burst',bytes((35+73*i)%256 for i in range(512)))]
    if path.parent.name == 'run2':
        patterns += [('burst_repeat_'+str(i),patterns[2][1]) for i in range(3)]
        patterns.append(('long_burst',bytes((13+29*i)%256 for i in range(1024))))
    expected = [('idle',b'')] + patterns
    for ms in (2,20,50):
        expected += [('break',b''),(f'recovery_{ms}',bytes((90,ms,193)))]
    assert len(rows)==len(expected)+1
    n=0
    bad=[]
    for row,(label,query) in zip(rows,expected):
        assert row['case']==label and bytes.fromhex(row.get('sent',''))==query
        got=bytes.fromhex(row['received'])
        n+=len(got)
        want=bytes(b^165 for b in query)
        if got!=want:
            i=next((i for i,(x,y) in enumerate(zip(got,want)) if x!=y),min(len(got),len(want)))
            bad.append((label,len(want),len(got),i))
    assert rows[-1]['case']=='summary' and rows[-1]['passed']==(not bad)
    print(path.parent.name,'received',n,'mismatches',bad)
    if path.parent.name=='run1':
        assert bad==[('burst',512,510,508)]
    else:
        assert not bad

for filename in sys.argv[1:]:
    check(Path(filename))
