"""Independent receivers for demo traces. Each change records (chip cycle, pins).
G0 is the low bit. An undriven clock reads low. A released open drain reads high.
"""


def check(name, edges, div):
    data = [(t, v & 1) for t, v in edges]
    falls = [t for (_, a), (t, b) in zip(data, data[1:]) if a and not b]
    rises = [t for (_, a), (t, b) in zip(data, data[1:]) if b and not a]
    low = [next((r for r in rises if r > t), t) - t for t in falls]
    clocks = [(t, v) for (_, prev), (t, v) in zip(edges, edges[1:])
              if not prev & 2 and v & 2]
    bits = ''.join(str(v & 1) for _, v in clocks)
    if name in ('swd', 'mdio', 'i2s'):
        assert all(v & 1 == a & 1 for (_, a), (_, v) in zip(edges, edges[1:])
                   if not a & 2 and v & 2), 'data changed at rising clock'
        if name == 'swd':
            assert len(bits) == 190 and bits[:144] == '1'*56 + '0111100111100111' + '1'*56 + '0'*8 + '10100101', bits
            assert all(b-a >= 4*div for (a,_), (b,_) in zip(clocks, clocks[1:]))
        elif name == 'mdio':
            assert bits == '1'*32 + '0101' + '00011' + '00101' + '10' + '1010010101011010', bits
            assert all(b-a == 6*div for (a,_), (b,_) in zip(clocks, clocks[1:]))
        else:
            assert len(bits) == 65
            assert all(b-a == 4*div for (a,_), (b,_) in zip(clocks, clocks[1:]))
            assert [int(bits[k:k+16], 2) for k in range(1,65,16)] == [33059,32766,21930,255]
            assert [v >> 2 & 1 for _,v in clocks] == [i//16 % 2 for i in range(65)]
    elif name == 'dshot':
        assert len(rises) == len(falls) == 16
        # The fractional accumulator rounds each interval to either adjacent
        # integer. Bound cumulative phase too, so a systematic slip fails.
        assert all(abs(b-a-16*div) < 1 for a,b in zip(rises,rises[1:]))
        assert all(abs(t-rises[0]-i*16*div) < 1 for i,t in enumerate(rises))
        widths = [b-a for a,b in zip(rises,falls)]
        assert all(min(abs(w-6*div), abs(w-12*div)) < 1 for w in widths)
        v = int(''.join('1' if w > 9*div else '0' for w in widths), 2)
        assert v >> 5 == 1000 and not v & 16
        assert (v & 15) ^ (v >> 4 & 15) ^ (v >> 8 & 15) ^ (v >> 12) == 0
    elif name in ('lin', 'dmx512'):
        lin = name == 'lin'
        assert low[0] == (56 if lin else 100)*div
        assert falls[1] - next(r for r in rises if r > falls[0]) == (8 if lin else 16)*div
        cursor = falls[1]
        for byte in ([0x55, 0x92, 0x34, 0xab, 0x8d] if lin else [0, 0x12, 0xe7]):
            start = next(t for t in falls if t >= cursor)
            frame = [0] + [(byte >> i) & 1 for i in range(8)] + [1]*(1 if lin else 2)
            for i, bit in enumerate(frame):
                mid = start + (4*i+2)*div
                assert next(b for t,b in reversed(data) if t <= mid) == bit
            cursor = start + 4*len(frame)*div
        assert data[-1][1] and falls[-1] < cursor
    elif name == 'onewire':
        assert low[0] == 100*div
        if len(low) == 1:
            return
        assert falls[1]-falls[0] >= 196*div
        assert all(b-a == 16*div for a,b in zip(falls[1:], falls[2:]))
        assert low[1:] == [(2 if x >> i & 1 else 12)*div for x in (0xcc, 0x44) for i in range(8)]
    elif name == 'cec':
        assert low == [37*div] + [(6 if bit == '1' else 15)*div for bit in '0100010011']
        assert falls[1]-falls[0] == 45*div
        assert all(b-a == 24*div for a,b in zip(falls[1:], falls[2:]))
    else:
        raise ValueError(name)
