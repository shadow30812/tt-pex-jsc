"""Counter-generated SPI block with CRC trailer and external pause input."""
from binascii import crc_hqx
import json
from pathlib import Path
import sys

import pexasm
from pexsim import Chip
from helpers import install, owner, run
from compare import decode


def stream(n, pause, seed=None):
    if n not in (256,1024,4096):
        raise ValueError('unsupported block size')
    # X counts down, and the producer transforms each word before CRC.
    count = n//2-1
    feed = f""".program count
.config in_base=8 autopush=1 push_thresh=16 chain_out=1
crc preset ccitt
crc init
ldx {count>>8}
ldx {count&255}
wait 1 pin 0
more: mov x, !x
crc feed 16
in x, 16
mov x, !x
jmp x--, more
mov x, crc
in x, 16
halt
"""
    send = f""".program send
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
    if seed is not None:
        if not 0 <= seed <= 7:
            raise ValueError('three-bit request required')
        feed = feed.replace('in_base=8','in_base=10').replace(
            'wait 1 pin 0','wait 1 gpio 8\nin pins, 3\nmov y, isr\nmov isr, null').replace(
            'more: mov x, !x','more: xor x, y\nmov x, !x').replace(
            'jmp x--, more','xor x, y\njmp x--, more')
    mask = seed or 0
    payload = b''.join((v^mask).to_bytes(2,'big') for v in range(65536-n//2,65536))
    crc = crc_hqx(payload,65535)
    payload += crc.to_bytes(2,'big')
    chip = Chip(has_codec=[False,True],has_crc=[True,False])
    images = []
    for e, src in enumerate([feed,send]):
        fw = pexasm.assemble(src)
        images.append(dict(words=fw.words,config=fw.config))
        install(chip,e,fw,CLKDIV_INT=1)
    for pin in (14,15,16):
        owner(chip,pin,3)
    run(chip,40,2,255)
    samples = []
    peak = 0
    for i in range(69*(n//2+1)+pause+40):
        hold = 160 <= i < 160+pause
        samples.append(chip.step((26 if hold else 10) | (mask<<5),255)['uo_out'] >> 3 & 7)
        peak = max(peak,len(chip.engines[1].tx))
    elapsed = decode(samples,payload)
    if peak != 4 or chip.engines[1].tx or (pause and len(set(samples[250:160+pause])) != 1):
        raise ValueError('backpressure')
    row = dict(name=f'block-{n}-{pause}',payload=payload.hex(),elapsed=elapsed,
               deadline=len(samples)-1,within=True,peak=peak,crc=crc,pause=pause,
               words=[len(im['words']) for im in images])
    if seed is not None:
        row['name'] += f'-request-{mask}'
        row['seed'] = mask
    print(row['name'],row['words'],peak,elapsed,hex(crc), flush=True)
    return row, dict(images=images,samples=samples)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    root.mkdir()
    rows = []
    for size in (256,1024,4096):
        for delay in (0,512):
            row,record = stream(size,delay)
            rows.append(row)
            (root/(row['name']+'.json')).write_text(json.dumps(record)+'\n')
    for seed in (0,3,7):
        row,record = stream(256,512,seed)
        rows.append(row)
        (root/(row['name']+'.json')).write_text(json.dumps(record)+'\n')
    (root/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')
