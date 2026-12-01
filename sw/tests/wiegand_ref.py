"""Wiegand reference, written from the interface as access-control readers use it (SIA AC-01),
not from the firmware: two lines, idle high; a 0 is a low pulse on DATA0, a 1 a low pulse on
DATA1; pulses of 20-100 us, 200 us to 20 ms apart; the frame ends when the pulses stop. The
26-bit format (HID H10301): even parity over bits 1-12, 8-bit facility code, 16-bit card number,
odd parity over bits 13-24. Also the FIFO word layouts of wiegand_tx.pex and wiegand_rx.pex."""


def h10301(facility, card):
    """26-bit frame as a bit list, first bit first."""
    body = [(facility >> (7 - i)) & 1 for i in range(8)] + [(card >> (15 - i)) & 1 for i in range(16)]
    even = sum(body[:12]) & 1                 # makes bits 0-12 even
    odd = 1 - (sum(body[12:]) & 1)            # makes bits 13-25 odd
    return [even] + body + [odd]


def h10301_ok(bits):
    return len(bits) == 26 and sum(bits[:13]) % 2 == 0 and sum(bits[13:]) % 2 == 1


def waveform(bits, rnd, pulse=(20, 100), space=(200, 2000)):
    """Reader output, one (DATA0, DATA1) sample per microsecond, with random pulse widths and
    spaces inside the ranges readers use."""
    w = []
    for b in bits:
        w += [(1, 1)] * rnd.randint(*space)
        w += [(1, 0) if b else (0, 1)] * rnd.randint(*pulse)
    return w


def decode(samples):
    """Bits from (DATA0, DATA1) samples, and the pulse widths and starts seen. Samples before the
    lines first go idle (the pads before the firmware's first instruction) are skipped."""
    bits, widths, starts, run, prev = [], [], [], 0, (1, 1)
    first = samples.index((1, 1))
    for t, s in enumerate(samples[first:], first):
        assert s != (0, 0), f"sample {t}: both lines low"
        if s != (1, 1):
            if prev == (1, 1):
                bits.append(1 if s == (1, 0) else 0)
                starts.append(t)
            run += 1
        elif run:
            widths.append(run)
            run = 0
        prev = s
    return bits, widths, starts


def tx_words(bits):
    words = [len(bits) - 1]
    for i in range(0, len(bits), 16):
        chunk = bits[i:i + 16]
        words.append(sum(b << (15 - k) for k, b in enumerate(chunk)))
    return words


def rx_words(bits):
    n = len(bits)
    full = n // 16 * 16
    words = [sum(b << (15 - k) for k, b in enumerate(bits[i:i + 16])) for i in range(0, full, 16)]
    words.append(sum(b << (n - full - 1 - k) for k, b in enumerate(bits[full:])))
    return words + [n]
