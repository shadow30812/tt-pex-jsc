"""Decode active-low envelopes from Pi GPIO kernel event timestamps."""
import json
import sys


def decode(name,edges):
    assert [e[1] for e in edges] == [0,1]*(len(edges)//2)
    gaps = [(b[0]-a[0])/1000 for a,b in zip(edges,edges[1:])]
    def near(actual, nominal):
        assert abs(actual-nominal) <= nominal*0.10, (actual,nominal)
    if name=='servo':
        assert len(gaps)==3
        near(sum(gaps[:2]),20000)
        near(gaps[0],gaps[2])
        return round((gaps[0]+gaps[2])/20)
    if name=='jvc':
        assert len(gaps)==35
        near(gaps[0],8432)
        near(gaps[1],4216)
        for high in gaps[2::2]:
            near(high,527)
        bits = [int(low>1054) for low in gaps[3::2]]
        for low,d in zip(gaps[3::2],bits):
            near(low,527*(1+2*d))
    else:
        assert name=='ht' and len(gaps)==51
        near(gaps[25],14400)
        words = []
        for pos in [0,26]:
            near(gaps[pos],400)
            bits = []
            for j in range(pos+1,pos+25,2):
                low,high = gaps[j:j+2]
                d = int(high>low)
                near(low,400*(2-d))
                near(high,400*(1+d))
                bits.append(d)
            words.append(bits)
        assert words[0]==words[1]
    return sum(b<<i for i,b in enumerate(bits))


def check(r):
    actual = decode(r['name'],r['edges'])
    tolerance = r['value']*.03 if r['name']=='servo' else 0
    assert abs(actual-r['value'])<=tolerance
    assert r['status'] & 0x101 == 1
    try:
        decode(r['name'],r['edges'][:-1])
    except AssertionError:
        return actual
    raise RuntimeError('truncation accepted')


if __name__=='__main__':
    records=[json.loads(l) for l in open(sys.argv[1])]
    assert [(r['name'],r['value']) for r in records]==[
        ('jvc',0xa853),('jvc',0x579c),('ht',0xd32),('ht',0x6a9),('servo',113),('servo',187)]
    for r in records:
        print(r['name'],r['value'],check(r))
