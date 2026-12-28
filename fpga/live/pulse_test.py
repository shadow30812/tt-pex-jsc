"""Exhaust all six-bit words with a 100-fold scaled tick and timer."""
import json,sys,subprocess
from pathlib import Path
images=json.loads(Path(__file__).with_name('images.json').read_text())
commands=['pin 255 2000']
for s in images['pulse_count']:
    if s.startswith('4040'): s='40400032'
    if s.startswith('404d'): s='404d008c'
    commands.append('spi '+s)
commands+=['pin 255 16000']
for word in range(64):
    commands+=['mark']
    for i in reversed(range(6)):
        width=500 if word>>i&1 else 2000
        commands.extend([f'pin 253 {width}',f'pin 255 {3500-width}'])
    commands+=['mark','pin 255 20000']
commands+=['mark']
s=subprocess.check_output([str(Path(sys.argv[1])/'Vtt_um_shadow30812_pex')],input='\n'.join(commands)+'\n',text=True)
marks=[]; edges=[]
for line in s.splitlines():
    cmd,t,*args=line.split()
    if cmd=='mark':marks.append(int(t))
    else: edges.append((int(t),int(args[0])))
for w in range(64):
    a,b,c=marks[2*w:2*w+3]
    seen=[(t-b,v) for t,v in edges if a<=t<c]
    n=w>>3
    if n^(w&7)==7:
        assert [v for t,v in seen]==[1,0]*(n+1) and seen[0][0]>0,(w,seen)
        assert all(y[0]-x[0]==750 for x,y in zip(seen,seen[1:]))
    else:assert not seen,(w,seen)
print('64/64 scaled words, eight response lengths')
