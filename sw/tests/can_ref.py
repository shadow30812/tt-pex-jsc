"""CAN 2.0A (classic, 11-bit identifier) data frame reference, written from the frame format of
Bosch CAN Specification 2.0 part A (the same as ISO 11898-1 for classic frames), before any
PEX firmware:

  SOF (0) | identifier, 11 bits MSB first | RTR (0 = data frame) | IDE (0) | r0 (0) |
  DLC, 4 bits | 0-8 data bytes, MSB first | CRC, 15 bits | CRC delimiter (1) |
  ACK slot | ACK delimiter (1) | end of frame, 7 x 1

Bit stuffing covers SOF to the end of the CRC sequence: after five equal bits the transmitter
inserts one bit of the opposite level, and the inserted bit counts toward the next run. The
CRC is CRC-15 with generator x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1 (0x4599), initial
value 0, over the unstuffed bits from SOF to the end of the data field. 0 is dominant, 1 is
recessive. A transmitter with nobody to acknowledge it leaves the ACK slot recessive.

Nothing here reads docs/isa.md or the firmware."""

POLY = 0x4599


def crc15(bits):
    """The CAN CRC, bit by bit as the specification's shift-register description reads."""
    crc = 0
    for b in bits:
        nxt = b ^ (crc >> 14 & 1)
        crc = crc << 1 & 0x7FFF
        if nxt:
            crc ^= POLY
    return crc


def msb(value, n):
    return [value >> (n - 1 - i) & 1 for i in range(n)]


def frame_bits(ident, data, rtr=0):
    """SOF to the end of the data field, unstuffed."""
    assert 0 <= ident < 1 << 11 and len(data) <= 8
    bits = [0] + msb(ident, 11) + [rtr, 0, 0] + msb(len(data), 4)
    for byte in data:
        bits += msb(byte, 8)
    return bits


def with_crc(ident, data):
    """SOF to the end of the CRC sequence, unstuffed: the stuffed part of the frame."""
    bits = frame_bits(ident, data)
    return bits + msb(crc15(bits), 15)


def stuff(bits, n=5):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == n:
            out.append(1 - b)
            run, last = 1, 1 - b
    return out


def wire_bits(ident, data):
    """Every bit level the transmitter puts on the bus, SOF to the end of frame."""
    return stuff(with_crc(ident, data)) + [1, 1, 1] + [1] * 7


def wave(bits, period, idle_before=0, idle_after=0):
    """Per-cycle levels for a bit sequence at `period` cycles per bit, recessive around it."""
    out = [1] * idle_before
    for k, b in enumerate(bits):
        out += [b] * (round((k + 1) * period) - round(k * period))
    return out + [1] * idle_after


def sample(levels, period):
    """Bit levels from a per-cycle wave: hard sync on SOF's falling edge, then one sample in
    the middle of each bit. A recessive-to-dominant edge between one sample point and the next
    starts the next bit there (resynchronisation, on the edges CAN uses for it)."""
    try:
        start = levels.index(0)
    except ValueError:
        return []
    bits = []
    while True:
        s = round(start + period / 2)
        if s >= len(levels):
            return bits
        bits.append(levels[s])
        hi = min(round(start + 1.5 * period), len(levels))
        edge = next((u for u in range(s + 1, hi) if levels[u - 1] == 1 and levels[u] == 0), None)
        start = edge if edge is not None else start + period


class FrameError(Exception):
    pass


def decode(bits):
    """Read one data frame from bus levels starting at SOF. Returns (ident, data). Raises
    FrameError on a stuff error, a bad CRC or a form error (a delimiter or EOF bit dominant)."""
    if not bits or bits[0] != 0:
        raise FrameError("no SOF")
    raw, run, last, i = [], 0, None, 0

    def take():
        nonlocal run, last, i
        while True:
            if i >= len(bits):
                raise FrameError("frame cut short")
            b = bits[i]
            i += 1
            if run == 5:                      # this one must be a stuff bit
                if b == last:
                    raise FrameError(f"stuff error at bus bit {i - 1}")
                run, last = 1, b
                continue
            run = run + 1 if b == last else 1
            last = b
            raw.append(b)
            return b

    def field(n):
        v = 0
        for _ in range(n):
            v = v << 1 | take()
        return v

    take()                                    # SOF
    ident = field(11)
    rtr, ide, _r0 = take(), take(), take()
    if ide:
        raise FrameError("extended frame")
    dlc = field(4)
    data = bytes(field(8) for _ in range(0 if rtr else min(dlc, 8)))
    covered = list(raw)
    crc = field(15)
    if crc != crc15(covered):
        raise FrameError(f"CRC {crc:#06x}, expected {crc15(covered):#06x}")
    if run == 5:                              # a stuff bit after the CRC is still stuffed
        take_stuff = bits[i] if i < len(bits) else None
        if take_stuff is None or take_stuff == last:
            raise FrameError("stuff error after the CRC")
        i += 1
    tail = bits[i:i + 10]
    if len(tail) < 10:
        raise FrameError("frame cut short in the trailer")
    if tail[0] != 1 or tail[2] != 1 or any(b != 1 for b in tail[3:10]):
        raise FrameError(f"form error in the trailer {tail}")
    return ident, data
