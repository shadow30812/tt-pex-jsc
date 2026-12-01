"""PS/2 reference, written from the interface as keyboards use it (IBM PS/2 Technical Reference),
not from the firmware. Device to host only: the device drives both lines, idle high.

One frame is 11 bits, each sent while CLK is high and read by the host on CLK's falling edge:
start (0), 8 data bits LSB first, odd parity (the 9 bits data + parity hold an odd number of
ones), stop (1). The device clocks at 10-16.7 kHz (a period of 60-100 us), sets DATA at least
5 us before the falling edge and holds it at least 5 us after the rising edge.

Time here is one sample per microsecond, so a sample list drives one chip cycle per sample."""

# Scan code set 2 (what a keyboard sends by default) for a few keys. A key press sends the
# code; a release sends 0xF0 then the code.
SCAN2 = {"a": 0x1C, "b": 0x32, "c": 0x21, "d": 0x23, "e": 0x24, "p": 0x4D, "s": 0x1B,
         "x": 0x22, "1": 0x16, "2": 0x1E, " ": 0x29, "enter": 0x5A}
BREAK = 0xF0


def frame(byte):
    """The 11 bits of one byte, first bit on the line first."""
    data = [(byte >> i) & 1 for i in range(8)]
    parity = 1 - (sum(data) & 1)
    return [0] + data + [parity, 1]


def decode_frame(bits):
    """The byte from 11 bits in line order; raises ValueError on a bad start, parity or stop."""
    if len(bits) != 11:
        raise ValueError(f"{len(bits)} bits, expected 11")
    if bits[0] != 0:
        raise ValueError("start bit is 1")
    if bits[10] != 1:
        raise ValueError("stop bit is 0")
    if sum(bits[1:10]) % 2 != 1:
        raise ValueError("parity error")
    return sum(b << i for i, b in enumerate(bits[1:9]))


def typed(text):
    """Bytes a keyboard sends when each key of `text` is pressed and released."""
    out = []
    for ch in text:
        out += [SCAN2[ch], BREAK, SCAN2[ch]]
    return out


def waveform(byte_list, rnd, period=(60, 100), gap=(100, 600), bad_parity=()):
    """(CLK, DATA) samples, one per microsecond, for a device sending `byte_list`. Each frame
    has its own clock period in `period`, frames are `gap` us apart, and the frames whose index
    is in `bad_parity` are sent with the parity bit flipped."""
    w = [(1, 1)] * rnd.randint(*gap)
    for k, byte in enumerate(byte_list):
        bits = frame(byte)
        if k in bad_parity:
            bits[9] ^= 1
        p = rnd.randint(*period)
        high, low = p - p // 2, p // 2
        for b in bits:
            setup = rnd.randint(5, high - 5)             # DATA changes 5 us or more before the fall
            w += [(1, w[-1][1])] * (high - setup) + [(1, b)] * setup
            w += [(0, b)] * low
        w += [(1, 1)] * rnd.randint(*gap)
    return w
