"""Recompute expected words and reply widths without the assembler or model."""
import json
import sys
from pathlib import Path


def check(path):
    rows=[json.loads(l) for l in Path(path).read_text().splitlines()]
    def take(case):
        row=rows.pop(0)
        assert row['case']==case and row['passed'],row
        return row
    def load(program):
        row=take('load')
        assert row['program']==program and 0<row['words']<=64,row
    load('wiegand_rx')
    for f,c in [(18,0x3456),(255,1),(0,0)]:
        r=take('wiegand')
        hi,lo,width=r['words']
        bits=f'{hi:016b}{lo:010b}'
        assert width==26 and len(bits)==26 and int(bits[1:9],2)==f and int(bits[9:25],2)==c
        assert bits[:13].count('1')%2==0 and bits[13:].count('1')%2==1
    load('ps2_rx_resync')
    for value in (28,None,90,255):
        r=take('ps2')
        if value is None:
            assert r['n']==4 and not r['words'] and r['flags']&1
        else:
            word,=r['words']
            assert word&0x803f==0x8000 and word>>6&255==value and (word>>6&511).bit_count()%2==1
    load('nec_rx')
    for a,b in [(18,52),(170,85),(0,255)]:
        x,y=take('nec')['words']
        assert (x&255,y&255)==(a,b) and (x>>8)^a==255 and (y>>8)^b==255
    load('fresh')
    for v,n in [(211,8),(210,8),(108,8),(211,4),(211,8),(109,8),(108,8)]:
        r=take('fresh')
        assert (v,n)==(r['value'],r['n'])
        t=r['edges_us']
        if v not in [211,108] or n!=8:
            assert not t
        else:
            assert len(t)==4 and 1000<=t[0]<=3000
            for dt,us in zip([b-a for a,b in zip(t,t[1:])],([2,3,5] if v==211 else [5,3,2])):
                assert abs(dt-us*1000)<=250,r
    if rows:
        load('pulse_count')
        for v,mode in [(0,'ok'),(7,'ok'),(3,'bad'),(3,'ok'),(6,'short'),(6,'ok'),
                       (1,'ok'),(2,'ok'),(4,'ok'),(5,'ok')]:
            r=take('pulse_count')
            assert (r['value'],r['mode'])==(v,mode)
            assert r['word']==((v<<3)|(7-v))^(mode=='bad')
            e=r['edges_us']
            assert len(e)==(2*(v+1) if mode=='ok' else 0)
            assert all(1200<=b-a<=1800 for a,b in zip(e,e[1:]))
        print('10 post-build pulse cases passed')
    assert not rows
    print('3 Wiegand, 4 PS/2, 3 NEC, 7 challenge cases passed')


if __name__=='__main__':
    if not __debug__: raise SystemExit('enable assertions')
    check(sys.argv[1])
