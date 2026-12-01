"""Wiegand firmware (sw/firmware/wiegand_tx.pex, wiegand_rx.pex) on pexsim, against the
reference in wiegand_ref.py (written from the interface, not from the firmware)."""

import random

import pytest

from helpers import firmware, install, owner
from pexsim import Chip
from pexsim import regs as R
from wiegand_ref import decode, h10301, h10301_ok, rx_words, tx_words, waveform

D0_OUT, D1_OUT = 17, 18          # TX: uo_out[6], uo_out[7]
D0_IN, D1_IN = 4, 5              # RX: G9 = ui_in[4], G10 = ui_in[5]


def test_reference_h10301():
    bits = h10301(0x7B, 0x3039)                # facility 123, card 12345
    assert h10301_ok(bits)
    assert bits[1:9] == [0, 1, 1, 1, 1, 0, 1, 1]
    for k in range(26):                        # any single bit error breaks a parity
        bad = list(bits)
        bad[k] ^= 1
        assert not h10301_ok(bad)


class Irq:
    """Counts one IRQ flag's raises; the host clears it each time. A set issued just before the
    clear lands one cycle after it, so a flag seen in two consecutive cycles is one raise."""

    def __init__(self, c, bit):
        self.c, self.mask, self.last, self.n = c, 1 << bit, False, 0

    def poll(self):
        f = bool(self.c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & self.mask)
        if f:
            self.c.write_reg(R.GLOBAL["IRQ_FLAGS"], self.mask)
            self.n += not self.last
        self.last = f


# ------------------------------------------------------------------ TX
def run_tx(frames, cycles, gap=600):
    c = Chip()
    install(c, 0, firmware("wiegand_tx"), CLKDIV_INT=1, TMR_RELOAD0=gap)
    owner(c, D0_OUT, 2)
    owner(c, D1_OUT, 2)
    feed = [w for f in frames for w in tx_words(f)]
    pads, irq = [], Irq(c, 1)
    for _ in range(cycles):
        if feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(0, 0)["uo_out"]
        pads.append(((o >> 6) & 1, (o >> 7) & 1))
        irq.poll()
    return pads, irq.n


def test_tx_h10301_timing():
    """One tick per cycle: 6-tick pulses (60 us at 10 us ticks), one bit every 104 ticks."""
    bits = h10301(0x7B, 0x3039)
    pads, sent = run_tx([bits], 26 * 104 + 800)
    got, widths, starts = decode(pads)
    assert got == bits and sent == 1
    assert set(widths) == {6}
    assert {b - a for a, b in zip(starts, starts[1:])} == {104}


@pytest.mark.parametrize("n", [1, 16, 34, 37])
def test_tx_lengths(n):
    bits = [random.Random(n).randint(0, 1) for _ in range(n)]
    pads, sent = run_tx([bits], n * 104 + 800)
    assert decode(pads)[0] == bits and sent == 1


def test_tx_frame_gap():
    """Two frames queued at once are sent with the frame gap between them."""
    a, b = h10301(1, 2), h10301(200, 65535)
    pads, sent = run_tx([a, b], 2 * (26 * 104 + 700))
    got, _, starts = decode(pads)
    assert got == a + b and sent == 2
    assert starts[26] - starts[25] >= 600


# ------------------------------------------------------------------ RX
def rx_chip(timeout):
    c = Chip()
    install(c, 1, firmware("wiegand_rx"), CLKDIV_INT=1, TMR_RELOAD0=timeout)
    return c


def drive_rx(c, samples):
    got, irq = [], Irq(c, 0)
    for d0, d1 in samples:
        c.step(d0 << D0_IN | d1 << D1_IN, 0)
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
        irq.poll()
    return got, irq.n


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rx_reader_waveforms(seed):
    """Frames of 26 (H10301), 32, 34 and 37 bits from a reader with random pulse widths
    (20-100 us) and spaces (200 us-2 ms), one cycle per microsecond, timeout 2.5 ms."""
    rnd = random.Random(seed)
    frames = [h10301(rnd.randrange(256), rnd.randrange(65536))]
    frames += [[rnd.randint(0, 1) for _ in range(n)] for n in (32, 34, 37)]
    c = rx_chip(2500)
    samples = [(1, 1)] * 50
    for f in frames:
        samples += waveform(f, rnd) + [(1, 1)] * 3000
    got, n = drive_rx(c, samples)
    assert got == [w for f in frames for w in rx_words(f)] and n == len(frames)


def test_rx_h10301_fields():
    """The host's view: facility and card number back out of the received words."""
    rnd = random.Random(7)
    c = rx_chip(2500)
    got, _ = drive_rx(c, [(1, 1)] * 50 + waveform(h10301(0x7B, 0x3039), rnd) + [(1, 1)] * 3000)
    w0, w1, n = got
    bits = [(w0 >> (15 - k)) & 1 for k in range(16)] + [(w1 >> (9 - k)) & 1 for k in range(10)]
    assert n == 26 and h10301_ok(bits)
    assert int("".join(map(str, bits[1:9])), 2) == 123
    assert int("".join(map(str, bits[9:25])), 2) == 12345


def test_tx_to_rx_on_one_chip():
    """TX on engine 0 wired to RX on engine 1 (G17 -> G9, G18 -> G10), as on a board."""
    c = Chip()
    install(c, 0, firmware("wiegand_tx"), CLKDIV_INT=1, TMR_RELOAD0=600)
    install(c, 1, firmware("wiegand_rx"), CLKDIV_INT=1, TMR_RELOAD0=300)
    owner(c, D0_OUT, 2)
    owner(c, D1_OUT, 2)
    frames = [h10301(5, 4242), [1, 0] * 20]
    feed = [w for f in frames for w in tx_words(f)]
    got, irq, ui = [], Irq(c, 0), 1 << D0_IN | 1 << D1_IN
    for _ in range(2 * (40 * 104 + 900)):
        if feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(ui, 0)["uo_out"]
        ui = ((o >> 6) & 1) << D0_IN | ((o >> 7) & 1) << D1_IN
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
        irq.poll()
    assert got == [w for f in frames for w in rx_words(f)] and irq.n == 2
