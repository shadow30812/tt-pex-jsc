"""PS/2 receiver (sw/firmware/ps2_rx.pex, and ps2_rx_resync.pex with a clock timeout) on
pexsim, against the keyboard model in ps2_ref.py (written from the PS/2 spec, not from the
firmware). The model gives one (CLK, DATA) sample per microsecond, run here as one sample per
clock cycle with CLKDIV 1, so timer values below are in microseconds."""

import random

import pytest

from helpers import firmware, install
from pexsim import Chip
from pexsim import regs as R
from ps2_ref import decode_frame, frame, typed, waveform

CLK_IN, DATA_IN = 3, 4           # ui_in bits: G8, G9
TIMEOUT_US = 1000                # ps2_rx_resync: 1 ms per CLK phase


def receive(samples, prog="ps2_rx"):
    """Run engine 0 with `prog` on the (CLK, DATA) samples; return (RX words, IRQ flag 0)."""
    c = Chip()
    install(c, 0, firmware(prog), CLKDIV_INT=1, TMR_PRESCALE=0, TMR_RELOAD0=TIMEOUT_US)
    got = []
    for clk, data in samples:
        c.step(clk << CLK_IN | data << DATA_IN, 0)
        while c.engines[0].rx.q:
            got.append(c.read_reg(R.eng(0, "RXFIFO")))
    return got, c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1


def to_bits(word):
    """The 11 frame bits in line order: autopush with in_shift=right leaves them in [15:5]."""
    return [(word >> (5 + i)) & 1 for i in range(11)]


def decode(words):
    return [decode_frame(to_bits(w)) for w in words]


@pytest.mark.parametrize("prog", ["ps2_rx", "ps2_rx_resync"])
def test_typed_pex(prog):
    """Typing "pex": press and release codes, 9 bytes."""
    sent = typed("pex")
    words, lost = receive(waveform(sent, random.Random(1)), prog)
    assert decode(words) == sent and not lost


@pytest.mark.parametrize("prog", ["ps2_rx", "ps2_rx_resync"])
def test_random_bytes(prog):
    """50 random bytes, so every data and parity pattern shows up."""
    rnd = random.Random(2)
    sent = [rnd.randrange(256) for _ in range(50)]
    words, _ = receive(waveform(sent, rnd), prog)
    assert decode(words) == sent


@pytest.mark.parametrize("period", [60, 100])
def test_clock_speeds(period):
    """The fastest (16.7 kHz) and slowest (10 kHz) keyboards."""
    rnd = random.Random(period)
    sent = [rnd.randrange(256) for _ in range(20)]
    words, _ = receive(waveform(sent, rnd, period=(period, period)))
    assert decode(words) == sent


def test_bad_parity_is_caught():
    """Frame 2 is sent with the parity bit flipped: the firmware passes it on as received, and
    the host's check rejects exactly that frame."""
    sent = typed("ab")
    words, _ = receive(waveform(sent, random.Random(3), bad_parity={2}))
    assert len(words) == len(sent)
    for k, w in enumerate(words):
        if k == 2:
            with pytest.raises(ValueError):
                decode_frame(to_bits(w))
        else:
            assert decode_frame(to_bits(w)) == sent[k]


def cut_frame(byte, n_bits, rnd):
    """A frame stopped after n_bits falling edges (device unplugged), CLK left high."""
    w = []
    for b in frame(byte)[:n_bits]:
        w += [(1, b)] * 40 + [(0, b)] * 40
    return w + [(1, 1)] * rnd.randint(1500, 3000)


def test_cut_frame_breaks_plain_receiver():
    """Why the timeout matters: after a cut-off frame, ps2_rx stays out of step."""
    rnd = random.Random(4)
    sent = typed("ab")
    words, _ = receive(cut_frame(0x5A, 4, rnd) + waveform(sent, rnd))
    with pytest.raises(ValueError):
        decode(words)


@pytest.mark.parametrize("n_bits", [1, 5, 10])
def test_resync_after_cut_frame(n_bits):
    """ps2_rx_resync drops the partial frame, raises IRQ 0, and receives the next ones."""
    rnd = random.Random(n_bits)
    sent = typed("ab")
    words, lost = receive(cut_frame(0x5A, n_bits, rnd) + waveform(sent, rnd), "ps2_rx_resync")
    assert decode(words) == sent and lost


def test_long_idle_is_not_a_timeout():
    """Seconds of idle line between frames are normal: no frame is dropped."""
    rnd = random.Random(5)
    sent = [0x1C, 0xF0, 0x1C]
    words, lost = receive(waveform(sent, rnd, gap=(5000, 8000)), "ps2_rx_resync")
    assert decode(words) == sent and not lost
