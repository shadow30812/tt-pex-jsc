"""CAN 2.0A on the PEX_CODEC1 chip (codec in engine 1, CRC unit in engine 0): can_crc.pex computes
the CRC-15, can_tx.pex sends the frame through the codec's NRZ stuffing, can_rx.pex receives one.
Checked against can_ref.py (Bosch CAN 2.0 part A), which was written before the firmware."""

import random

import pytest

import can_ref as C
from helpers import firmware, go, install, owner
from pexsim import Chip
from pexsim import regs as R

TXD, RXD = 0, 3                     # G0 to the transceiver's TXD, G3 from its RXD
CAN_CTRL = 0x0731                   # en, NRZ, stuff after 5 equal bits, idle driven recessive
FRAMES = [(0x123, b"\x11\x22"), (0x000, bytes(8)), (0x7FF, b"\xff\xff\xff"),
          (0x555, b""), (0x0F0, b"\x0f\xf0\x00\xff\x55\xaa\x01\x80")]


def chip():
    return Chip(n_engines=2, imem_depth=64, fifo_depth=4, has_codec=[False, True],
                has_crc=[True, False])


def words(bits):
    """Count word, then the bits MSB first, 16 per word (the firmware's TX FIFO format)."""
    out = [len(bits) - 1]
    for k in range(0, len(bits), 16):
        chunk = bits[k:k + 16]
        out.append(int("".join(map(str, chunk)), 2) << (16 - len(chunk)))
    return out


def unpack(ws, n):
    bits = []
    for k, w in enumerate(ws):
        m = min(16, n - 16 * k)
        bits += [w >> (m - 1 - i) & 1 for i in range(m)]
    return bits


def step(c, cycles, feed=None, rx=None, line_in=None, wave=None):
    """Step the chip; feed = {engine: [words]}; rx = {engine: list to fill}; line_in: per-cycle
    levels on RXD (recessive after it); wave: list to fill with TXD."""
    feed = {e: list(v) for e, v in (feed or {}).items()}
    for t in range(cycles):
        for e, q in feed.items():
            if q and len(c.engines[e].tx) < 4:
                c.write_reg(R.eng(e, "TXFIFO"), q.pop(0))
        level = line_in[t] if line_in is not None and t < len(line_in) else 1
        o = c.step(0, level << RXD)
        if wave is not None:
            wave.append((o["uio_out"] >> TXD) & 1 if (o["uio_oe"] >> TXD) & 1 else 1)
        for e, got in (rx or {}).items():
            while c.engines[e].rx.q:
                got.append(c.read_reg(R.eng(e, "RXFIFO")))


def crc_on_chip(c, bits):
    got = []
    step(c, 40 + 3 * len(bits), feed={0: words(bits)}, rx={0: got})
    assert len(got) == 1
    return got[0]


def codec_setup(c, period, pins):
    c.write_reg(R.eng(1, "CDC_CTRL"), CAN_CTRL)
    c.write_reg(R.eng(1, "CDC_BITP"), round(period * 16))
    c.write_reg(R.eng(1, "CDC_PINS"), pins)
    c.write_reg(R.eng(1, "CDC_SMASK"), 0)


def test_reference_crc_check_value():
    # the published CRC-15/CAN check value: "123456789", MSB first
    assert C.crc15([b for ch in b"123456789" for b in C.msb(ch, 8)]) == 0x059E


@pytest.mark.parametrize("ident,data", FRAMES)
def test_crc_engine_matches_reference(ident, data):
    c = chip()
    install(c, 0, firmware("can_crc"))
    bits = C.frame_bits(ident, data)
    assert crc_on_chip(c, bits) == C.crc15(bits)
    assert crc_on_chip(c, C.with_crc(ident, data)) == 0       # intact frame: remainder 0


@pytest.mark.parametrize("ident,data", FRAMES)
@pytest.mark.parametrize("period", [37, 74])                  # 1 Mbit/s and 500 kbit/s at 37 MHz
def test_tx_frame_on_the_wire(ident, data, period):
    """The host gives the frame without its CRC; engine 0 computes the CRC, engine 1 sends the
    frame. The reference decoder reads the wire: identifier, data, CRC, stuffing, trailer."""
    c = chip()
    install(c, 0, firmware("can_crc"))
    tx = firmware("can_tx")
    install(c, 1, tx, start=False)
    codec_setup(c, period, TXD)
    owner(c, TXD, 3)
    go(c, 1)
    bits = C.frame_bits(ident, data)
    crc = crc_on_chip(c, bits)
    wave = []
    step(c, int(period * (len(C.wire_bits(ident, data)) + 20)),
         feed={1: words(bits + C.msb(crc, 15))}, wave=wave)
    assert not c.engines[1].trapped
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1
    assert C.decode(C.sample(wave, period)) == (ident, data)
    # the bus levels themselves are the reference frame, stuff bits included
    t0 = wave.index(0)
    ref = C.wave(C.wire_bits(ident, data), period)
    assert wave[t0:t0 + len(ref)] == ref
    assert all(v == 1 for v in wave[:t0])                      # recessive before SOF


@pytest.mark.parametrize("skew", [-0.01, 0, 0.01])
@pytest.mark.parametrize("ident,data", FRAMES)
def test_rx_frame_from_reference(ident, data, skew):
    """The bench drives a reference frame at a bit rate 1 % off; engine 1 returns the destuffed
    bits, and engine 0's CRC over them is 0."""
    period = 37
    c = chip()
    install(c, 0, firmware("can_crc"))
    install(c, 1, firmware("can_rx"), start=False)
    codec_setup(c, period, RXD << 5)
    go(c, 1)
    want = C.with_crc(ident, data)
    line = C.wave(C.wire_bits(ident, data), period * (1 + skew), idle_before=60)
    got = []
    step(c, len(line) + 100, feed={1: [len(want) - 1]}, rx={1: got}, line_in=line)
    assert unpack(got, len(want)) == want
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 2
    assert not c.read_reg(R.eng(1, "CDC_STAT")) >> 13 & 1        # no stuff error
    assert crc_on_chip(c, unpack(got, len(want))) == 0


def test_rx_reports_stuff_error():
    """Six dominant bits in a row (an error flag, or a broken transmitter) is a stuff error."""
    period = 37
    c = chip()
    install(c, 1, firmware("can_rx"), start=False)
    codec_setup(c, period, RXD << 5)
    go(c, 1)
    bits = C.stuff(C.with_crc(0x000, b"\x00"))
    bits = bits[:3] + [0] * 6 + bits[3:]                        # breaks the rule early on
    line = C.wave(bits, period, idle_before=60)
    step(c, len(line) + 100, feed={1: [20]}, line_in=line)
    assert c.read_reg(R.eng(1, "CDC_STAT")) >> 13 & 1


def test_round_trip_random_frames():
    """Engine 1 sends, the wire loops back to its own receiver after reloading: 20 random
    frames through can_crc, can_tx, the reference and can_rx."""
    rng = random.Random(7)
    for _ in range(20):
        ident, data = rng.randrange(1 << 11), bytes(rng.randrange(256) for _ in range(rng.randrange(9)))
        c = chip()
        install(c, 0, firmware("can_crc"))
        install(c, 1, firmware("can_tx"), start=False)
        codec_setup(c, 37, TXD)
        owner(c, TXD, 3)
        go(c, 1)
        bits = C.frame_bits(ident, data)
        full = bits + C.msb(crc_on_chip(c, bits), 15)
        wave = []
        step(c, 37 * (len(full) + 40), feed={1: words(full)}, wave=wave)
        assert C.decode(C.sample(wave, 37)) == (ident, data)
        c2 = chip()
        install(c2, 0, firmware("can_crc"))
        install(c2, 1, firmware("can_rx"), start=False)
        codec_setup(c2, 37, RXD << 5)
        go(c2, 1)
        got = []
        step(c2, len(wave) + 100, feed={1: [len(full) - 1]}, rx={1: got}, line_in=[1] * 50 + wave)
        assert unpack(got, len(full)) == full
        assert crc_on_chip(c2, full) == 0
