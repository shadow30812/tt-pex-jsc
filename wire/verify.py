"""Replay five declarations and independently check raw images and evidence."""
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import hashlib

from model import run
from certify import certify
from partition import compile_pair
from peer import requests

root = Path(__file__).resolve().parents[1]


def verify(folder=None):
    fresh = folder is not None
    trial = root/'wire/trial'
    for index in range(1,6):
        key = f'{index:02}'
        src = trial/(key+'.json')
        spec = json.loads(src.read_bytes())
        evidence = root/'wire/records'/key
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(folder)/key if fresh else Path(tmp)/key
            if not fresh:
                subprocess.run([sys.executable,'-m','partition',str(src),str(out)],
                               stdout=subprocess.DEVNULL,check=True)
            cert = certify(out,spec)
            assert cert == json.loads((evidence/'certificate.json').read_bytes())
            if fresh:
                for file in ['result.json','witness.json']:
                    assert (out/'rtl'/file).read_bytes()==(evidence/file).read_bytes()
                assert (out/'gate/result.json').read_bytes()==(evidence/'result.json').read_bytes()
            data = json.loads((evidence/'result.json').read_bytes())
            events = json.loads((evidence/'witness.json').read_bytes())
            assert data['spec']==spec and not data['management']
            for e,name in enumerate(['TARGET','ANSWER']):
                assert hashlib.sha256((out/f'e{e}.pex').read_bytes()).hexdigest()==data[name]['sha256']
        results = run(spec)
        assert len(events)==18 and len(data['rows'])==6
        charges=[]
        for i,(row,p) in enumerate(zip(data['rows'],requests(spec),strict=True)):
            assert p.channel==row['selector'] and results[i]==row['observed']==row['expected']
            changes={t:v for t,v,_ in row['edges']}
            pad=0
            for t in range(row['A'],row['edges'][-1][0]+2):
                pad=changes.get(t,pad)
                p.step(t,pad)
            p.finish(results[i])
            assert row['edges']==p.edges
            s,token,push=events[i*3:i*3+3]
            assert [s[1:],token[1:],push[1:]]==[['tx_pop',p.channel],['tx_pop',65535],['chain_push',p.expected<<8]]
            assert row['start'] < s[0] < row['A'] < token[0] < p.edges[0][0]
            assert 0 < token[0]-row['A'] <= cert['token_cycles']
            assert p.edges[-1][0] <= push[0] <= row['A'] + row['scl_low']
            charges.append(push[0]-row['A'])
        assert max(charges)<=cert['bound_cycles']<spec['deadline_cycles']
        print('  measured',max(charges),'certified',cert['bound_cycles'],'SCL low',max(r['scl_low'] for r in data['rows']))
    try:
        compile_pair(json.loads((trial/'06.json').read_bytes()))
    except ValueError as exc:
        assert 'strict deadline' in str(exc)
        print('06 correctly rejected',exc)
    else:
        raise RuntimeError('one-clock control passed')


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('enable Python assertions')
    verify(*sys.argv[1:])
