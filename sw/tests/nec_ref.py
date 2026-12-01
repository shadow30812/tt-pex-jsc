"""NEC infrared protocol reference, written from the protocol description only (not from the
PEX firmware). Used by the flexibility case study (docs/case_study.md) to check nec_tx/nec_rx.

NEC: unit T = 562.5 us. A frame is a 16 T burst, an 8 T space, 32 bits LSB first
(address, ~address, command, ~command) and a final 1 T burst. A bit is a 1 T burst followed by
a 1 T space (0) or a 3 T space (1). A repeat code is a 16 T burst, a 4 T space and a 1 T burst.
Bursts are a 38 kHz carrier (duty 1/4 to 1/3). An IR receiver module (TSOP type) removes the
carrier and drives its output LOW during a burst.
"""

T_US = 562.5
CARRIER_HZ = 38_000


def frame_bits(addr, cmd):
    """The 32 data bits in the order they are sent."""
    word = addr | (~addr & 0xFF) << 8 | cmd << 16 | (~cmd & 0xFF) << 24
    return [(word >> i) & 1 for i in range(32)]


def envelope(addr=None, cmd=None, repeat=False):
    """Burst/space list [(burst?, duration_us)] for one frame or one repeat code."""
    seg = [(1, 16 * T_US)]
    if repeat:
        return seg + [(0, 4 * T_US), (1, T_US)]
    seg.append((0, 8 * T_US))
    for b in frame_bits(addr, cmd):
        seg += [(1, T_US), (0, (3 if b else 1) * T_US)]
    return seg + [(1, T_US)]


def receiver_output(segments, sample_us, idle_us=5 * T_US):
    """What a receiver module outputs, sampled every sample_us: 1 = idle/space, 0 = burst."""
    out, t = [], 0.0
    for burst, dur in [(0, idle_us)] + segments + [(0, idle_us)]:
        t += dur
        while len(out) * sample_us < t:
            out.append(0 if burst else 1)
    return out


def runs(levels):
    """Run-length encode a 0/1 list: [(level, length)]."""
    r = []
    for v in levels:
        if r and r[-1][0] == v:
            r[-1][1] += 1
        else:
            r.append([v, 1])
    return [tuple(x) for x in r]


def demodulate(pad, gap):
    """Envelope of a carrier waveform (1 = LED on): a burst lasts while the pad goes high again
    within `gap` samples. Returns 1 for burst, 0 for space, per sample."""
    env = [0] * len(pad)
    last = None
    for i, v in enumerate(pad):
        if v:
            if last is not None and i - last <= gap:
                for k in range(last, i + 1):
                    env[k] = 1
            env[i] = 1
            last = i
    return env


def split_frames(env, gap):
    """Cut a per-sample envelope (1 = burst) into frames at spaces longer than `gap` samples."""
    out, cur, idle = [], [], 0
    for v in env:
        cur.append(v)
        idle = 0 if v else idle + 1
        if idle > gap and any(cur):
            out.append(cur)
            cur, idle = [], 0
    return out


def decode(segments, tol=0.15):
    """Decode a burst/space list [(burst?, duration_us)] (leading/trailing spaces allowed).
    Returns ('frame', addr, cmd), ('repeat',) or raises ValueError. Each mark and space must be
    within tol (fraction) of its nominal length; the address/command inverses are checked."""
    seg = list(segments)
    while seg and not seg[0][0]:
        seg.pop(0)
    while seg and not seg[-1][0]:
        seg.pop()

    def near(d, n):
        return abs(d - n * T_US) <= tol * n * T_US

    def need(i, burst, n):
        if i >= len(seg) or seg[i][0] != burst or not near(seg[i][1], n):
            got = seg[i] if i < len(seg) else None
            raise ValueError(f"segment {i}: want {'burst' if burst else 'space'} {n} T, got {got}")

    need(0, 1, 16)
    if len(seg) == 3 and near(seg[1][1], 4):
        need(2, 1, 1)
        return ("repeat",)
    need(1, 0, 8)
    if len(seg) != 2 + 2 * 32 + 1:
        raise ValueError(f"{len(seg)} segments, want 67")
    word = 0
    for k in range(32):
        need(2 + 2 * k, 1, 1)
        d = seg[3 + 2 * k][1]
        if near(d, 1):
            bit = 0
        elif near(d, 3):
            bit = 1
        else:
            raise ValueError(f"bit {k}: space of {d:.0f} us")
        word |= bit << k
    need(66, 1, 1)
    a, na, c, nc = (word >> 0) & 0xFF, (word >> 8) & 0xFF, (word >> 16) & 0xFF, word >> 24
    if a ^ na != 0xFF or c ^ nc != 0xFF:
        raise ValueError(f"inverse check failed: {word:#010x}")
    return ("frame", a, c)


def decode_levels(env, sample_us, tol=0.15):
    """decode() for a per-sample envelope (1 = burst)."""
    return decode([(v, n * sample_us) for v, n in runs(env)], tol)
