"""Continuous simulation at 4 clocks/tick. One scaled clock is 125 us."""
import sys
from pexsim import Chip
from build import build
from check import check


def run():
    frames = [bytes.fromhex(f) for f in build()]
    chip = Chip()
    code = frames[0][2:]
    assert chip.load(0,[int.from_bytes(code[i:i+2],'big') for i in range(0,len(code),2)])
    for _,addr,hi,lo in frames[1:]:
        chip.write_reg(addr,4 if addr==0x40 else hi*256+lo)
    t,prev = 0,1
    edges = []

    def drive(level, clocks):
        nonlocal t,prev
        for _ in range(clocks):
            chip.step(0xff if level else 0xd7, 0xfc | level<<1 | prev)
            t += 125000
            value = 1 - (chip.pins.uio_oe & 1)
            if value!=prev:
                edges.append([t,value])
                prev=value

    drive(1, 808)
    for profile in (-4,0,4):
        for word in range(256):
            requests=[]
            for i,bit in enumerate(f'{word:08b}'):
                width=(5+20*int(bit)+profile)*8
                period=(250 if i==7 else 45-profile)*8
                requests.append([t,0])
                drive(0,width)
                requests.append([t,1])
                drive(1,period-width)
            check(dict(word=word,requests=requests,end=t,edges=edges))
            assert not chip.engines[0].halted and not chip.engines[0].trapped
            edges.clear()
        print(profile, 'ms width perturbation: 256 valid and invalid patterns checked')


if __name__=='__main__':
    if not __debug__:
        sys.exit('Enable assertions')
    run()
