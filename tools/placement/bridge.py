"""A byte-wide, handshaked peer feeds arbitrary data during transmission."""
from binascii import crc_hqx
import json
from pathlib import Path
from random import Random
import sys

import pexasm
from pexsim import Chip
from helpers import install, owner, run
from compare import decode
from check import need


def sources(n):
    if n not in (256,1024,4096):
        raise ValueError('unsupported size')
    count = n//2-1
    feed = f""".program input
.side_set 1
.config in_base=0 in_shift=left ss_base=17
crc preset ccitt side 0
crc init side 0
ldy {count>>8} side 0
ldy {count&255} side 0
more: wait 1 gpio 8 side 0
in pins, 8 side 0
wait 0 gpio 8 side 1
wait 1 gpio 8 side 0
in pins, 8 side 0
mov x, !isr side 0
crc feed 16 side 0
mov isr, x side 0
push block chain side 0
wait 0 gpio 8 side 1
jmp y--, more side 0
mov isr, crc side 0
push block chain side 0
halt side 0
"""
    send = f""".program shift
.side_set 2
.config in_base=8 out_count=1 ss_base=14 out_base=16 out_shift=left
ldy {(count+1)>>8} side 2
ldy {(count+1)&255} side 2
wait 1 pin 0 side 2
next: wait 0 pin 1 side 0
pull block side 0
set x, 15 side 0
bit: out pins, 1 side 0 [1]
jmp x--, bit side 1 [1]
nop side 0
jmp y--, next side 0
halt side 2
"""
    return feed,send


class Peer:
    def __init__(self,n):
        self.raw = Random(0x50e0+n).randbytes(n)
        data = bytes(v^255 for v in self.raw)
        self.expected = data + crc_hqx(data,65535).to_bytes(2,'big')
        self.index = self.start = self.max_wait = 0
        self.valid = True

    def inputs(self,t):
        return (self.raw[self.index] if self.index<len(self.raw) else 0,
                int(self.valid),int(160 <= t < 672))

    def update(self,t,ack):
        if ack and self.valid:
            self.max_wait = max(self.max_wait,t-self.start)
            self.index += 1
            self.valid = False
        elif not ack and not self.valid and self.index<len(self.raw):
            self.start = t+1
            self.valid = True

    def check(self,samples):
        need(self.index == len(self.raw) and self.max_wait > 200,'missing backpressure')
        return decode(samples,self.expected)


def model(n):
    peer = Peer(n)
    chip = Chip(has_codec=[False,True],has_crc=[True,False])
    images = []
    for e,src in enumerate(sources(n)):
        fw = pexasm.assemble(src)
        install(chip,e,fw,CLKDIV_INT=1)
        images.append(dict(words=fw.words,config=fw.config))
    for pin in (14,15,16):
        owner(chip,pin,3)
    owner(chip,17,2)
    run(chip,40,2,255)
    samples,acks = [],[]
    peak = 0
    for t in range(40*n+1200):
        b,valid,pause = peer.inputs(t)
        out = chip.step(2+8*valid+16*pause,b)['uo_out']
        samples.append(out>>3 & 7)
        acks.append(out>>6 & 1)
        peer.update(t,acks[-1])
        peak = max(peak,len(chip.engines[1].tx))
    elapsed = peer.check(samples)
    need(peak == 4,'FIFO never filled')
    print(n,elapsed,peak,peer.max_wait,peer.expected[-2:].hex(),flush=True)
    return dict(images=images,samples=samples,acks=acks,elapsed=elapsed,
                size=n,wait=peer.max_wait,peak=peak)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    root.mkdir()
    for size in (256,1024,4096):
        (root/f'peer-{size}.json').write_text(json.dumps(model(size))+'\n')
