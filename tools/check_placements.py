"""Replay every fitting placement with a deterministic payload per length."""
import pexasm
from partition import serial_sources, schedule
from helpers import install, owner, run, uo_bit
from pexsim import Chip

for mode in ['uart','spi']:
    count = 0
    margins = []
    for n in range(1, 49):
        payload = bytes((i*137+n*37)%256 for i in range(n))
        for k in range(1,min(16,n)+1):
            try:
                programs = list(map(pexasm.assemble, serial_sources(payload,k,mode)))
            except pexasm.AsmError as err:
                assert '64' in str(err.errors[0]), err.errors
                continue
            if max(len(fw.words) for fw in programs)>64:
                continue
            chip = Chip()
            for e,fw in enumerate(programs):
                install(chip,e,fw,CLKDIV_INT=1)
            for pin in ([13] if mode=='uart' else [14,15,16]):
                owner(chip,pin,3)
            run(chip,20,0,255)
            bound = schedule(n,k,mode)['bound_cycles']
            out = run(chip,bound+12,8,255)
            if mode=='uart':
                tx = uo_bit(out,2)
                end = 0
                result = []
                for _ in payload:
                    start = tx.index(0,end)
                    assert tx[start+38]
                    result.append(sum(tx[start+6+4*i]<<i for i in range(8)))
                    end = start+40
            else:
                clk,cs,mosi = (uo_bit(out,b) for b in (3,4,5))
                end = cs.index(1,cs.index(0))
                bits = [mosi[i] for i in range(1,len(clk)) if clk[i] and not clk[i-1] and not cs[i]]
                assert len(bits)==n*8,(mode,n,k,bits)
                result = [sum(bits[j+i]<<(7-i) for i in range(8)) for j in range(0,len(bits),8)]
            assert bytes(result)==payload and end<=bound,(mode,n,k,result,payload,end,bound)
            count += 1
            margins.append(bound-end)
    assert count == {"uart": 160, "spi": 128}[mode]
    print(mode,count,min(margins),max(margins))
