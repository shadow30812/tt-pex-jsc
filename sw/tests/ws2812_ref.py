"""WS2812B reference receiver, from the datasheet timing only (not from the firmware).

Each bit is a high pulse then a low gap, 1.25 us +- 600 ns in total:
    0: T0H 0.40 us, T0L 0.85 us        1: T1H 0.80 us, T1L 0.45 us        each +- 150 ns
A low line for at least RES (50 us; 280 us on newer parts) latches the data.
"""

T0H, T0L, T1H, T1L, TOL = 400, 850, 800, 450, 150
RES_NS = 50_000


def pulses(wave, ns):
    """Runs of a 0/1 waveform sampled every `ns` ns: [(level, duration_ns)]."""
    out = []
    for v in wave:
        if out and out[-1][0] == v:
            out[-1][1] += ns
        else:
            out.append([v, ns])
    return [tuple(p) for p in out]


def decode(wave, ns):
    """Frames of bits, each frame ended by a reset-length low. Raises ValueError on any pulse
    outside the datasheet windows. A gap longer than the bit's low time but shorter than RES
    is out of spec (the LED may or may not latch) and is an error too."""
    ps = pulses(wave, ns)
    while ps and ps[0][0] == 0:
        ps.pop(0)                               # line low before the first bit
    frames, bits = [], []
    for k, (lvl, d) in enumerate(ps):
        if lvl == 1:
            if abs(d - T0H) <= TOL:
                bits.append(0)
            elif abs(d - T1H) <= TOL:
                bits.append(1)
            else:
                raise ValueError(f"high pulse {d} ns fits neither T0H nor T1H")
            continue
        if d >= RES_NS:                         # latch: frame complete
            frames.append(bits)
            bits = []
            continue
        if k == len(ps) - 1:                    # capture ended inside a gap
            continue
        want = T1L if bits[-1] else T0L
        if abs(d - want) > TOL:
            raise ValueError(f"low gap {d} ns after a {bits[-1]}: want {want} +- {TOL}")
    if bits:
        frames.append(bits)
    return frames


def colours(bits):
    """24 bits per LED, G R B, MSB first -> [(r, g, b)]."""
    if len(bits) % 24:
        raise ValueError(f"{len(bits)} bits is not whole LEDs")
    out = []
    for i in range(0, len(bits), 24):
        g, r, b = (sum(bits[i + 8 * j + k] << (7 - k) for k in range(8)) for j in range(3))
        out.append((r, g, b))
    return out
