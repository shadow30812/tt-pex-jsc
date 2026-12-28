"""Flip every firmware bit once. Compare the externally visible drive schedule."""
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root/'sw'), str(root/'sw/tests')]
from helpers import setup, owner, firmware


def trace(fw, words, width, half, key):
    chip = setup(words, **dict(fw.config, CLKDIV_INT=1))
    owner(chip, 0, 2)
    driven = []
    chip.run(32, uio_in=255)
    for i in reversed(range(width)):
        for clk in (0,8):
            for _ in range(half):
                v = chip.step(clk,254 | (key>>i & 1))
                if v['uio_oe']:
                    return None
    for t in range(320):
        v = chip.step(0,255)
        if v['uio_oe']:
            driven.append((t,v['uio_oe'],v['uio_out'] & v['uio_oe']))
    return driven


def run(row, width, half, key, reply):
    fw = firmware('held%d'%row)
    ref = trace(fw,fw.words,width,half,key)
    assert ref and ref[0][0] == 17, str(ref)[:80]
    assert ref == [(ref[0][0]+32*i+t,1,0) for i in range(8)
                   for t in range(20 if reply>>i & 1 else 8)]
    assert trace(fw,fw.words,width,half,key^1) == []
    survivors = []
    for bit in range(len(fw.words)*16):
        image = fw.words.copy()
        image[bit//16] ^= 1<<(bit%16)
        if trace(fw,image,width,half,key) == ref and trace(fw,image,width,half,key^1) == []:
            survivors.append(bit)
    return dict(row=row,total=len(fw.words)*16,survivors=survivors)


if __name__ == '__main__':
    rows = [(11,21,0x370,0x76),(12,23,0x396,0xed),(10,29,0x371,0xa5)]
    print(json.dumps([run(i,*r) for i,r in enumerate(rows)],indent=2))
