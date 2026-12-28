"""Follow-up stimuli for the single-bit mutations in faults.json, using the same model."""
import json
from pathlib import Path
from multiprocessing import Pool
from mutate import setup,owner,firmware

cases=[(11,21,0x370,0x76),(12,23,0x396,0xed),(10,29,0x371,0xa5)]


def exercise(args):
    row,bit=args
    n,half,key,answer=cases[row]
    fw=firmware('held%d'%row)
    words=fw.words.copy()
    if bit>=0: words[bit//16]^=1<<(bit%16)
    chip=setup(words,**dict(fw.config,CLKDIV_INT=1))
    owner(chip,0,2)
    def check(clk,data,count,expected=()):
        for i in range(count):
            out=chip.step(clk,data)
            if out['uio_oe']!=int(i in expected) or out['uio_out']&out['uio_oe']:
                return False
        return True
    if not check(0,255,32):return 'startup'
    waveform={17+k*32+j for k in range(8) for j in range(20 if answer>>k&1 else 8)}
    def send(word,count=n,hang=False):
        for i in reversed(range(n-count,n)):
            data=254|(word>>i&1)
            if not check(0,data,half) or not check(8,data,half):return False
        if hang and not check(8,data,256):return False
        return check(0,255,320,waveform if word==key and count==n else ())
    for label,count,hang in [('low',n-2,False),('high',n-2,True),('one',1,False)]:
        if not send(key,count,hang):return label
        if not send(key):return label+'-recovery'
    for idx in range(n):
        if not send(key^(1<<idx)):return 'corrupt-'+str(idx)
        if not send(key):return 'retry-'+str(idx)
    if not send(key) or not send(key):return 'consecutive'
    return 'survived'


if __name__=='__main__':
    assert [exercise((r,-1)) for r in range(3)]==['survived']*3
    base=json.loads(Path(__file__).with_name('faults.json').read_text())
    tasks=[(r['row'],b) for r in base for b in r['survivors']]
    assert len(tasks)==507
    with Pool(8) as workers:
        results=workers.map(exercise,tasks,chunksize=3)
    records=[dict(row=r,bit=b,word=b//16,first_failure=v) for (r,b),v in zip(tasks,results)]
    print(json.dumps(records,indent=1))
