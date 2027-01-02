"""Build fresh open-drain transmitters for the existing Acorn loader."""
import json
from pathlib import Path
import pexasm
from regs import pex_regs as R

root = Path(__file__).resolve().parent


def hold(n):
    out = []
    while n:
        k = min(16,n)
        n -= k
        out.append(f'nop [{k-1}]')
    return '\n'.join(out)


def source(name):
    common = f""".program {name}
.config set_base=0 set_count=1 out_shift=right
pull block
wait 0 gpio 8
"""
    if name=='jvc':
        # 10 ticks per unit. LSB first. Leave the optical carrier to a driver.
        return common+f"""set y, 15
set pins, 1 [15]
{hold(144)}
set pins, 0 [15]
{hold(64)}
mark: set pins, 1 [8]
out x, 1
set pins, 0 [7]
jmp !x, done
{hold(20)}
done: jmp y--, mark
set pins, 1 [9]
set pins, 0
halt
"""
    if name=='ht':
        # Duplicate the word loop in IMEM to leave both counters free.
        s = common+'mov isr, osr\n'
        for i in range(2):
            if i:
                s += 'set x, 27\ngap: jmp x--, gap [9]\nmov osr, isr [5]\n'
            s += f"""set pins, 1 [6]
set y, 11
b{i}: set pins, 0 [5]
out x, 1
jmp !x, z{i}
set pins, 1 [13]
jmp end{i}
z{i}: nop [7]
set pins, 1 [6]
end{i}: jmp y--, b{i}
set pins, 0
"""
        return s+'halt\n'
    # 10 us units. Complementary countdown determines exact start spacing.
    return common+"""mov x, osr
ldy 7
ldy 205
sub y, x
sub x, 2
mov isr, x
set pins, 1
p: jmp x--, p
set pins, 0
mov x, isr
q: jmp y--, q
set pins, 1
r: jmp x--, r
set pins, 0
halt
"""


def build():
    for name,div,values in [('jvc',2635,[0xa853,0x579c]),('ht',2500,[0xd32,0x6a9]),
                            ('servo',500,[113,187])]:
        fw = pexasm.assemble(source(name))
        assert len(fw.words) <= 64
        setup = [b'\x80\0'+b''.join(w.to_bytes(2,'big') for w in fw.words)]
        def write(addr,value):
            setup.append(bytes([64,addr,value>>8,value&255]))
        for k,v in dict(fw.config,CLKDIV_INT=div).items():
            write(R.eng(0,getattr(R,'E_'+k)),v)
        write(R.PIN_OD,1)
        write(R.PIN_INV_LO,1)
        write(R.PIN_OWNER0,2)
        write(R.CTRL,1)
        for value in values:
            yield dict(name=name,divider=div,value=value,words=len(fw.words),
                       frames=[x.hex() for x in setup+[bytes([192,value>>8,value&255]),
                                                    bytes([64,R.eng(0,R.E_DBG),0,0])]])


if __name__=='__main__':
    print(json.dumps(list(build()),indent=2))
