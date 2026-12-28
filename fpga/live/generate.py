"""Run from repository root with PYTHONPATH=sw."""
from pathlib import Path
import json
from pexasm import assemble
from regs import pex_regs as R


def frames(path,settings,invert=False):
    fw=assemble(Path(path).read_text())
    assert len(fw.words)<=64
    out=[bytes([128,0])+b''.join(v.to_bytes(2,'big') for v in fw.words)]
    def write(a,v):
        out.append(bytes([64,a,v>>8,v&255]))
    for k,v in dict(fw.config,**settings).items():
        write(R.eng(0,getattr(R,'E_'+k)),v)
    if invert:
        write(R.PIN_OD,1)
        write(R.PIN_INV_LO,1)
        write(R.PIN_OWNER0,2)
    write(R.CTRL,1)
    write(R.eng(0,R.E_DBG),0)
    return [v.hex() for v in out]


programs={}
for name,cfg in [('wiegand_rx',dict(TMR_RELOAD0=25000,TMR_PRESCALE=49)),
                 ('ps2_rx_resync',dict(TMR_PRESCALE=49)),
                 ('nec_rx',dict(CLKDIV_INT=1757,CLKDIV_FRAC=208))]:
    programs[name]=frames('sw/firmware/'+name+'.pex',cfg)
programs['fresh']=frames('tools/fresh/fresh.pex',{},True)
programs['pulse_count']=frames('fpga/live/pulse_count.pex',{},True)
print(json.dumps(programs,indent=2))
