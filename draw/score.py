"""Independent exact transition reference. Run normally with assertions enabled."""
if not __debug__:
    raise RuntimeError("assertions required")


def bits(n, width, little=False):
    return [(n >> k) & 1 for k in (range(width) if little else reversed(range(width)))]


def cases(i):
    vectors = [(0x59,0xa6),(0x837,0x5ca),(0x8759ce,0x3ac621),
               (0xa853,0x579c),(0xd32,0x6a9),(113,187),(0xf7be,0x7deb),
               (0x83,0x5e),(0xa39,0x476),(0x752,0xcab),(5,12),(9,6)]
    return [dict(tx=[] if 7 <= i <= 10 else [n], cycles=20000,
                 initial=int(i in (7,9,10)), value=n) for n in vectors[i-1]]


def peer(i, case, edges):
    n = case["value"]
    e = len(edges)
    if i == 7 and 3 <= e <= 82:
        return ((0x5a41ff | n << 24) >> ((e-3)//2)) & 1
    if i == 8 and e:
        return (n >> max(0,7-(e-1)//2)) & 1
    if i in (9,10) and 2 <= e <= 33:
        frame = (0xc000 | n << 1 | (n >> 1 & 1)) if i == 9 else n << 2
        return frame >> (15-(e-2)//2) & 1
    return case["initial"]


def reference(i,n):
    states = []
    lo, hi = {7:(40,600),9:(20,100),10:(20,100),
              11:(15,200),12:(30,200)}.get(i,(4,160))
    if i in (1,3):
        for d in bits(n,8 if i == 1 else 24):
            states.extend([2*d,2*d+1,2*d])
        states += [0,4,0] if i == 1 else [0]
    elif i == 2:
        states = [5,1]
        for d in bits(n,16):
            states.extend([1+2*d,2*d,1+2*d])
        states.append(5)
    elif i in (4,5,6):
        if i == 4:
            widths = [832,416]
            for d in bits(n,16,True):
                widths.extend([52,52+104*d])
            widths.append(52)
        elif i == 5:
            word = [40]
            for d in bits(n,12,True):
                word.extend([80-40*d,40+40*d])
            widths = word + [1440] + word
        else:
            widths = [n,2000-n,n]
        return [1,0]*((len(widths)+1)//2), [(w-w//10,w+w//10) for w in widths]
    elif i == 7:
        states = [7,3]
        for d in bits(0xffffff4201,40,True):
            states.extend([2*d,2*d+1])
        states.append(7)
    elif i == 8:
        states = [2,0]+[1,0]*7
    elif i in (9,10):
        states = [2,0]+[1,0]*16+[2]
    elif i == 11:
        states = [2*n,2*n+1,2*n,0]
    elif i == 12:
        states = [1,1+2*n,2*n,1+2*n,1]
    else:
        raise ValueError(i)
    out = [b for a,b in zip([0]+states,states) if a != b]
    return out, [(lo,hi)]*(len(out)-1)


def check(i, case, edges, rx):
    n = case["value"]
    states, limits = reference(i,n)
    assert edges and len(edges)==len(states), "edge count"
    assert [p for t,p in edges]==states, "pad sequence"
    gaps = [b[0]-a[0] for a,b in zip(edges,edges[1:])]
    assert all(g>0 for g in gaps), "time order"
    if i == 6:
        assert abs(sum(gaps[:2])-2000)<=60, "period"
        assert all(abs(g-n)*100<=3*n for g in gaps[::2]), "width"
    else:
        assert all(a<=g<=b for g,(a,b) in zip(gaps,limits)), "edge timing"
    assert rx == ([n] if 7<=i<=10 else []), "RX"


if __name__ == "__main__":
    for i in range(1,13):
        for c in cases(i):
            states, limits = reference(i,c["value"])
            t, edges = 0, []
            for p,(a,b) in zip(states,[(1,1)]+limits):
                t += (a+b)//2
                edges.append([t,p])
                assert peer(i,c,edges) in (0,1)
            rx = [] if c["tx"] else [c["value"]]
            check(i,c,edges,rx)
            for bad,r in [([],rx),(edges,rx+[1]),(edges[:-1]+[[t+3000,p]],rx),
                          ([[1,states[0]^32]]+edges[1:],rx)]:
                try:
                    check(i,c,bad,r)
                except AssertionError:
                    continue
                raise RuntimeError(i)
    print("24 positives and 96 negatives passed")
