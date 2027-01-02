"""Reedlink wire checker. Caller verifies FIFO activity, status and completion."""


def check(trace, payload, grant):
    """Check observed pin levels and return the cycle of FRAME deassertion."""
    assert grant in (0, 1)
    assert 1 <= len(payload) <= 3 and all(0 <= b <= 255 for b in payload)
    bits = [0]  # arbitration
    if grant:
        for byte in payload:
            for value in ([0x7D, byte] if byte in (0x7D, 0x7E) else [byte]):
                bits.extend((value >> shift) & 1 for shift in range(7, -1, -1))

    frame = rise = fall = end = None
    pulses = prev = 0
    for t, sample in enumerate(trace):
        pins = sample & 7
        if end is not None:
            assert not pins, ("activity after FRAME", t)
            continue
        if not pins & 1:
            assert not pins, ("activity outside FRAME", t)
            if frame is not None:
                assert not prev & 2 and fall is not None, ("missing CLK fall", t)
                assert pulses == len(bits), ("pulse count", pulses, len(bits))
                assert 2 <= t - fall <= 128, ("FRAME tail", t - fall)
                assert t < 8192, ("no time for status", t)
                end = t
            continue
        if frame is None:
            assert 8 <= t <= 128, ("FRAME start", t)
            frame = t
        if not grant or (fall is None and not (prev & 2 and not pins & 2)):
            assert not pins & 4, ("unexpected DATA", t)
        if pins & 2:
            assert not (pins ^ prev) & 4, ("DATA changed with CLK high", t)
            if not prev & 2:
                assert pulses < len(bits), ("extra pulse", t)
                if not pulses:
                    assert 4 <= t - frame <= 128, ("arbitration start", t)
                else:
                    limit = 256 if (pulses - 1) % 8 == 0 else 64
                    assert 2 <= t - fall <= limit, ("CLK low", t, t - fall)
                assert not (pins ^ trace[t - 2]) & 4, ("DATA setup", t)
                assert pins >> 2 == bits[pulses], ("wrong bit", t, pulses)
                rise = t
                pulses += 1
        elif prev & 2:
            assert 2 <= t - rise <= 64, ("CLK high", t, t - rise)
            fall = t
        prev = pins
    assert end is not None, "no completed FRAME"
    return end


if __name__ == "__main__":
    arb = [0] * 8 + [1] * 4 + [3] * 2
    denied = arb + [1, 1, 0]
    assert check(denied, [0x7E], 0) == 16
    sent = arb.copy()
    for bit in "0111110101111110100000010111110101111101":
        low = 5 if bit == "1" else 1
        sent.extend([low, low, low + 2, low + 2])
    sent += [1, 1, 0, 0]
    data = [0x7E, 0x81, 0x7D]
    assert check(sent, data, 1) == 176
    for bad, grant in [(denied[1:], 0), (denied + [1], 0), (sent, 0),
                       (sent[:13] + sent[14:], 1), (sent[:-4] + [1, 0], 1),
                       (sent[:18] + [1] + sent[19:], 1),
                       (sent[:18] + [1, 1, 3, 3] + sent[22:], 1)]:
        try:
            check(bad, data, grant)
        except AssertionError:
            continue
        raise AssertionError("accepted malformed trace")
