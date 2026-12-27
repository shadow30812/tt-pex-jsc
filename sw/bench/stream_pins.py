"""Decode measured edges against fixed wire fixtures without the host encoders."""

SERIAL = {
    "modbus": (19200, "01030000000ac5cd"),
    "ubx": (115200, "b5620a0400000e34"),
    "dynamixel": (1000000, "ffff010201fb"),
    "crsf": (416666, "c80a0800a8000f0004d24ced"),
    "mavlink": (57600, "fe092a0101000000000002000003031132"),
    "msp": (115200, "244d3c000101"),
    "slip": (115200, "c001dbdcdbdd02c0"),
    "midi": (31250, "b00740"),
}


def check(name, edges, hz, end):
    assert edges[0][1] == 0 and edges[-1][1] == 1
    start = edges[0][0]
    rate = SERIAL[name][0] if name in SERIAL else {"dali": 2400, "rc5": 1125, "sirc": 1e6/600}[name]
    span = hz / rate
    data = []
    for (t, level), (u, _) in zip(edges, edges[1:]):
        units = round((u-t)/span)
        assert units > 0 and abs((u-t) - units*span) <= 2, (name, t, u, units, span)
        data.extend([level]*units)
    idle = int((end - edges[-1][0]) / span)
    data.extend([1]*idle)
    if name in SERIAL:
        packet = bytes.fromhex(SERIAL[name][1])
        width = 11 if name == "modbus" else 10
        for index, expected in enumerate(packet):
            frame = data[index*width:(index+1)*width]
            assert frame[0] == 0 and frame[9:] == [1]*(width-9)
            assert sum(bit << i for i, bit in enumerate(frame[1:9])) == expected
        used = len(packet)*width
        if name == "modbus":
            assert len(data)-used >= 39
    elif name == "sirc":
        assert data[:5] == [0, 0, 0, 0, 1]
        used = 5
        code = 0
        for i in range(12):
            n = data.index(1, used) - used
            assert n in (1, 2)
            code |= (n-1) << i
            used += n+1
        assert code & 127 == 21 and code >> 7 == 1
    else:
        if name == "rc5":
            data.insert(0, 1)  # The first half of the start bit is idle.
            used, expected = 28, (7 << 11) | (5 << 6) | 17
        else:
            used, expected = 34, 0x1fe80
            assert len(data) >= used+4
        value = 0
        for i in range(0, used, 2):
            a, b = data[i:i+2]
            assert a != b
            value = value*2 + (a if name == "rc5" else b)
        assert value == expected
    assert all(data[used:]), (name, "extra edges")
