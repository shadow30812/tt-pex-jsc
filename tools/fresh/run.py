"""PYTHONPATH=sw python3 tools/fresh/run.py /tmp/pex17driver [scale]"""
import json, subprocess, sys
from pathlib import Path
from pexasm import assemble
from regs import pex_regs as R

def frames():
    fw=assemble(Path(__file__).with_name('fresh.pex').read_text())
    yield bytes([0x80,0])+b''.join(w.to_bytes(2,'big') for w in fw.words)
    def wr(a,v): return bytes([64,a,v>>8,v&255])
    for k,v in fw.config.items():
        yield wr(R.eng(0,getattr(R,'E_'+k)),v)
    for a,v in [(R.PIN_OD,1),(R.PIN_INV_LO,1),(R.PIN_OWNER0,2),(R.CTRL,1),(R.eng(0,R.E_DBG),0)]:
        yield wr(a,v)

def run(exe,scale):
    stream=[]
    for frame in frames():
        if frame[:2]==bytes([64,R.eng(0,R.E_CLKDIV_INT)]):
            frame=frame[:2]+(5000//scale).to_bytes(2,'big')
        stream.append('spi '+frame.hex())
    ms=50000//scale
    cases=[]
    def pins(d,c,n): stream.append(f'pin {252+d+2*c} {n}')
    def case(v,half,n=8,stall=False):
        stream.append('mark')
        for i in range(n):
            bit=(v>>(7-i))&1
            pins(bit,0,half*ms)
            pins(bit,1,half*ms)
        if stall: pins(1,1,12*ms)
        stream.append('mark')
        pins(1,0,40*ms)
        cases.append((v,half,n,stall))
    pins(1,0,2*ms)
    for h in (2,3,4):
        for v in (range(256) if scale>1 else [0xd3,0x6c,0xd2,0x6d]):
            case(v,h)
    for stall in (False,True):
        for n in range(1,8):
            case(0xd3,3,n,stall)
            case(0x6c,3)
    stream.append('mark')
    out=subprocess.check_output([str(Path(exe)/'Vtt_um_shadow30812_pex')],input='\n'.join(stream)+'\n',text=True)
    marks=[]; edges=[]
    for line in out.splitlines():
        cmd,t,*data=line.split()
        if cmd=='mark': marks.append(int(t))
        else: edges.append((int(t),int(data[0])))
    assert len(marks)==2*len(cases)+1
    timing=[]
    for i,(v,h,n,stall) in enumerate(cases):
        begin,end,next_start=marks[2*i:2*i+3]
        got=[(t-end,level) for t,level in edges if begin<=t<next_start]
        if n==8 and v in (0xd3,0x6c):
            assert [level for _,level in got]==[1,0,1,0],(i,v,h,n,got)
            t=[a for a,_ in got]
            widths=[(b-a)/ms for a,b in zip(t,t[1:])]
            assert ms<=t[0]<=3*ms and all(abs(a-b)<=.25 for a,b in zip(widths,[2,3,5] if v==211 else [5,3,2])),(i,v,h,got)
            timing.append([v,h,t[0]/ms,*widths])
        else: assert not got,(i,v,h,n,got)
    print(json.dumps(dict(scale=scale,cases=len(cases),reply_ms=timing,cycles=marks[-1]),indent=2))

if __name__=='__main__':run(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 1)
