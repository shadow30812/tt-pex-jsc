"""Line codec (isa.md section 13) on pexsim.

The references here are written from the protocol standards, not from isa.md: a USB
low-speed line encoder/decoder (USB 2.0 section 7.1: NRZI, bit stuffing after six ones, SYNC,
SE0 SE0 J end of packet), Manchester (IEEE 802.3 polarity) and CAN-style NRZ with a stuff bit
after five equal bits. The codec has to agree with them on the wire."""

import random

import pytest

from helpers import (CRC, IN, IRQ, JMP, JMPF, MOV, NOP, OUT, PULL, PUSH, SYS, WAIT, W, go,
                     owner, setup)
from pexsim import Chip
from pexsim import regs as R

DP, DM = 0, 1                       # G0 = D+, G1 = D- (uio[0], uio[1])
SYNC = 0x80


def CODEC(op, arg=0):
    return W(0xE, op << 5 | arg)


def ctrl(coding, diff=0, stuff_n=0, equal=0, idle_drive=0, idle_level=0, inv=0, en=1):
    """CDC_CTRL from its fields; stuff_n = 0 means no stuffing."""
    return (en | coding << 1 | diff << 3 | int(stuff_n > 0) << 4 | equal << 5
            | (max(stuff_n, 1) - 1) << 6 | idle_drive << 9 | idle_level << 10 | inv << 11)


USB_CTRL = ctrl(1, diff=1, stuff_n=6)


def bitp(cycles):
    return round(cycles * 16)


# ------------------------------------------------------------------ USB low-speed reference
def usb_bits(data):
    """Bits on the wire after stuffing (USB 2.0 7.1.9): LSB first, a 0 after six 1s."""
    out, ones = [], 0
    for byte in data:
        for i in range(8):
            b = (byte >> i) & 1
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                out.append(0)
                ones = 0
    return out


def usb_symbols(data, stuff=True):
    """Line symbols ('J', 'K', '0' for SE0) of a packet, including SYNC and EOP (7.1.7)."""
    bits = usb_bits(data) if stuff else [(byte >> i) & 1 for byte in data for i in range(8)]
    level, syms = "J", []
    for b in bits:
        if b == 0:                                   # NRZI: 0 = change, 1 = no change
            level = "K" if level == "J" else "J"
        syms.append(level)
    return syms + ["0", "0", "J"]


LS = {"J": (0, 1), "K": (1, 0), "0": (0, 0)}         # low-speed: J is D- high


def usb_wave(syms, period, start=0.0):
    """Per-cycle (D+, D-) for symbols of `period` cycles (may be fractional)."""
    n = int(start + len(syms) * period) + 1
    wave = [LS["J"]] * n
    for k, s in enumerate(syms):
        for t in range(int(start + k * period), int(start + (k + 1) * period)):
            wave[t] = LS[s]
    return wave


def usb_decode(wave, period):
    """Decode the first packet in a per-cycle (D+, D-) waveform -> (bytes, eop seen)."""
    t0 = next(i for i, s in enumerate(wave) if s == LS["K"])
    bits, prev, ones, k = [], "J", 0, 0
    while True:
        t = int(t0 + (k + 0.5) * period)
        if t >= len(wave):
            return None, False
        s = wave[t]
        if s == (0, 0):
            eop = all(wave[int(t0 + (k + j + 0.5) * period)] == LS[c]
                      for j, c in ((1, "0"), (2, "J")))
            break
        level = "J" if s == LS["J"] else "K"
        b = int(level == prev)
        prev = level
        k += 1
        if ones == 6:                                # stuffed bit: must be 0, dropped
            assert b == 0, "stuff bit missing"
            ones = 0
            continue
        ones = ones + 1 if b else 0
        bits.append(b)
    assert len(bits) % 8 == 0, f"{len(bits)} bits is not whole bytes"
    data = bytes(sum(bits[8 * j + i] << i for i in range(8)) for j in range(len(bits) // 8))
    return data, eop


def bus(o):
    """(D+, D-) on the cable: driven by the chip when oe, else the D- pull-up gives J."""
    oe, out = o["uio_oe"], o["uio_out"]
    dp = (out >> DP) & 1 if (oe >> DP) & 1 else 0
    dm = (out >> DM) & 1 if (oe >> DM) & 1 else 1
    return dp, dm


# ------------------------------------------------------------------ programs
# transmit: bytes from the TX FIFO, then an end of packet
TX_PROG = [
    PULL(),                       # 0  first byte
    OUT(4, 8),                    # 1  out codec, 8
    PULL(blk=0),                  # 2  FLAG = 1 when the FIFO is empty
    JMPF(3, 5),                   # 3  jmpf flag, 5
    JMP(0, 1),                    # 4
    CODEC(2),                     # 5  codec eop
    WAIT(1, 3, 3),                # 6  wait 1 event txidle
    IRQ(0, 0),                    # 7  irq set 0
    SYS(1),                       # 8  halt
]
# receive: hunt for SYNC, then bytes into the RX FIFO until the end of packet
RX_PROG = [
    CODEC(0),                     # 0  codec hunt
    IN(4, 8),                     # 1  in codec, 8 (autopush 8)
    JMPF(3, 4),                   # 2  jmpf flag, 4: frame over
    JMP(0, 1),                    # 3
    IRQ(0, 1),                    # 4  irq set 1
    JMP(0, 0),                    # 5  hunt for the next packet
]
RX_ONCE = RX_PROG[:5] + [SYS(1)]  # one packet, then halt (keeps the error bits)
SHIFT_R = R.shiftctrl(push_thresh=8, autopush=1, in_right=1, out_right=1)


def usb_codec(c, e, period, sync=True):
    c.write_reg(R.eng(e, "CDC_CTRL"), USB_CTRL)
    c.write_reg(R.eng(e, "CDC_BITP"), bitp(period))
    c.write_reg(R.eng(e, "CDC_PINS"), DP)
    c.write_reg(R.eng(e, "CDC_SYNC"), 0x8000 if sync else 0)
    c.write_reg(R.eng(e, "CDC_SMASK"), 0xFF00 if sync else 0)


def codec_chip():
    return Chip(n_engines=2, imem_depth=64, fifo_depth=4, has_codec=True)


def run(c, cycles, feed=(), e_tx=0, e_rx=None, wave_in=None, loop=False):
    """Step the chip; feed bytes to e_tx's TX FIFO; collect RX FIFO words of e_rx."""
    feed = list(feed)
    wave, got = [], []
    uio_in = 0b10                                    # idle J: D- pulled up
    for t in range(cycles):
        if feed and len(c.engines[e_tx].tx) < 4:
            c.write_reg(R.eng(e_tx, "TXFIFO"), feed.pop(0))
        if wave_in is not None:
            dp, dm = wave_in[t] if t < len(wave_in) else LS["J"]
            uio_in = dp << DP | dm << DM
        o = c.step(0, uio_in)
        wave.append(bus(o))
        if loop:
            dp, dm = bus(o)
            uio_in = dp << DP | dm << DM
        if e_rx is not None:
            while c.engines[e_rx].rx.q:
                got.append(c.read_reg(R.eng(e_rx, "RXFIFO")) >> 8)
    return wave, got


# ------------------------------------------------------------------ USB tests
@pytest.mark.parametrize("period", [24, 26.6875, 32])
def test_usb_tx_matches_reference(period):
    pkt = bytes([SYNC, 0xC3, 0x00, 0xFF, 0xFF, 0x3F, 0x7E, 0x12])   # long runs of ones
    c = codec_chip()
    setup(TX_PROG, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 0, period)
    owner(c, DP, 2)
    owner(c, DM, 2)
    go(c, 0)
    wave, _ = run(c, int(period * 120), feed=pkt)
    data, eop = usb_decode(wave, period)
    assert data == pkt and eop
    # every symbol lasts one bit time, to the cycle (fractional periods round per bit)
    t0 = wave.index(LS["K"])
    syms = usb_symbols(pkt)
    for k, s in enumerate(syms):
        a, b = round(t0 + k * period), round(t0 + (k + 1) * period)
        assert all(w == LS[s] for w in wave[a + 1:b - 1]), f"symbol {k}"
    # after the EOP's J the chip lets go of the bus
    end = round(t0 + len(syms) * period) + 3
    assert c.read_reg(R.eng(0, "CDC_STAT")) >> 10 & 1 == 0
    assert all(w == LS["J"] for w in wave[end:])
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1


@pytest.mark.parametrize("skew", [1.0, 1.015, 0.985])
def test_usb_rx_from_reference(skew):
    pkt = bytes([SYNC, 0x2D, 0x00, 0x10, 0xFF, 0xFF, 0xFE, 0x01])
    c = codec_chip()
    setup(RX_ONCE, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 0, 24)
    go(c, 0)
    wave = [LS["J"]] * 50 + usb_wave(usb_symbols(pkt), 24 * skew)
    _, got = run(c, len(wave) + 200, wave_in=wave, e_rx=0)
    assert bytes(got) == pkt[1:]                     # SYNC is consumed by the hunt
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 2
    stat = c.read_reg(R.eng(0, "CDC_STAT"))
    assert stat >> 11 & 3 == 3 and not stat >> 13 & 3       # ended, no errors


def test_usb_rx_reports_stuff_error():
    pkt = bytes([SYNC, 0xFF, 0xFF])
    c = codec_chip()
    setup(RX_ONCE, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 0, 24)
    go(c, 0)
    wave = [LS["J"]] * 50 + usb_wave(usb_symbols(pkt, stuff=False), 24)
    run(c, len(wave) + 100, wave_in=wave, e_rx=0)
    assert c.read_reg(R.eng(0, "CDC_STAT")) >> 13 & 1


@pytest.mark.parametrize("seed", range(6))
def test_usb_loopback_random_packets(seed):
    """Engine 0 transmits, engine 1 receives on the same pair, several packets each."""
    rnd = random.Random(seed)
    period = rnd.choice([24, 26.6875, 30.5])
    c = codec_chip()
    setup(TX_PROG[:7] + [JMP(0, 0)], e=0, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    setup(RX_PROG, e=1, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    for e in (0, 1):
        usb_codec(c, e, period)
    owner(c, DP, 2)
    owner(c, DM, 2)
    go(c, 1)
    go(c, 0)
    for _ in range(3):
        body = bytes(rnd.choice([0xFF, 0x00, rnd.randrange(256)]) for _ in range(rnd.randint(1, 12)))
        wave, got = run(c, int(period * 10 * (len(body) + 4)) + 100, feed=[SYNC, *body],
                        e_rx=1, loop=True)
        assert bytes(got) == body


def test_usb_tx_underrun_ends_frame():
    prog = [PULL(), OUT(4, 8), PULL(), OUT(4, 8), SYS(1)]     # second byte comes too late
    c = codec_chip()
    setup(prog, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 0, 24)
    owner(c, DP, 2)
    owner(c, DM, 2)
    go(c, 0)
    wave, _ = run(c, 24 * 14, feed=[SYNC])
    data, eop = usb_decode(wave, 24)
    assert data == bytes([SYNC]) and eop
    assert c.read_reg(R.eng(0, "CDC_STAT")) >> 15 & 1


def test_in_codec_with_receiver_off_sets_flag():
    prog = [IN(4, 8), JMPF(3, 3), SYS(1), IRQ(0, 2), SYS(1)]
    c = codec_chip()
    setup(prog, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 0, 24)
    go(c, 0)
    c.run(20)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 4


def test_codec_line_symbols():
    prog = [CODEC(3, 2), NOP(), NOP(), CODEC(3, 3), NOP(), NOP(), CODEC(3, 1), NOP(), NOP(),
            CODEC(3, 0), SYS(1)]
    c = codec_chip()
    setup(prog, chip=c, start=False)
    usb_codec(c, 0, 24)
    owner(c, DP, 2)
    owner(c, DM, 2)
    go(c, 0)
    wave, _ = run(c, 16)
    # instruction in cycle t -> codec register at t+1 -> pad at t+2
    assert wave[2:5] == [LS["K"]] * 3 and wave[5:8] == [LS["0"]] * 3
    assert wave[8:11] == [LS["J"]] * 3 and c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0
    assert all(w == LS["J"] for w in wave[11:])      # released: the pull-up holds J
    assert c.engines[0].pins_seen()[1] & 3 == 0


def test_codec_absent_traps():
    for w in (CODEC(0), IN(4, 8), OUT(4, 8), WAIT(1, 3, 3)):
        c = Chip()
        setup([w], chip=c)
        c.run(4)
        assert c.engines[0].trapped, hex(w)
    for w in (CODEC(4), CODEC(0, 1), CODEC(3, 4), WAIT(1, 3, 9)):
        c = codec_chip()
        setup([w], chip=c)
        c.run(4)
        assert c.engines[0].trapped, hex(w)


def codec1_chip():
    """The hardened codec variant (isa.md build parameters): codec and no CRC unit in engine 1,
    CRC and no codec in engine 0."""
    return Chip(n_engines=2, imem_depth=64, fifo_depth=4, has_codec=[False, True],
                has_crc=[True, False])


def test_codec1_per_engine_features():
    # engine 0: codec instructions trap, CRC works
    for w in (CODEC(0), IN(4, 8), OUT(4, 8), WAIT(1, 3, 3)):
        c = codec1_chip()
        setup([w], e=0, chip=c)
        c.run(4)
        assert c.engines[0].trapped, hex(w)
    c = codec1_chip()
    setup([CRC(3, 1), CRC(0), NOP()], e=0, chip=c)
    c.run(6)
    assert not c.engines[0].trapped and c.read_reg(R.eng(0, "CRC_CFG")) != 0
    # engine 1: every CRC use traps (crc op, in/out ... crc, mov from crc), the codec works
    for w in (CRC(0), CRC(1, 8), CRC(2), CRC(3, 1), IN(1, 8, crc=1), OUT(1, 8, crc=1),
              MOV(1, 0, 5)):
        c = codec1_chip()
        setup([w], e=1, chip=c)
        c.run(4)
        assert c.engines[1].trapped, hex(w)
    c = codec1_chip()
    setup([CODEC(0), IN(1, 8), OUT(1, 8), MOV(1, 0, 4), NOP()], e=1, chip=c)
    c.run(12)
    assert not c.engines[1].trapped
    # engine 1's CRC registers read 0 and ignore writes; its codec registers are there
    for name in ("CRC_CFG", "CRC_POLY_LO", "CRC_POLY_HI", "CRC_RESID_LO", "CRC_RESID_HI"):
        c.write_reg(R.eng(1, name), 0x1234)
        assert c.read_reg(R.eng(1, name)) == 0, name
    assert c.read_reg(R.eng(1, "CRC_RESULT")) == 0
    c.write_reg(R.eng(1, "CDC_BITP"), 0x01AB)
    assert c.read_reg(R.eng(1, "CDC_BITP")) == 0x01AB
    c.write_reg(R.eng(0, "CDC_BITP"), 0x01AB)
    assert c.read_reg(R.eng(0, "CDC_BITP")) == 0


def test_codec1_usb_on_engine_1():
    """USB low speed with the codec in engine 1 only: engine 1 transmits a packet that the
    reference decoder reads, then receives a reference packet (both-engine build: the tests
    above)."""
    period = 26.6875
    pkt = bytes([SYNC, 0xC3, 0x00, 0xFF, 0x7E])
    c = codec1_chip()
    setup(TX_PROG, e=1, chip=c, start=False, SHIFTCTRL=SHIFT_R)
    usb_codec(c, 1, period)
    owner(c, DP, 3)                                  # owner code 3 = engine 1 (regs.yaml)
    owner(c, DM, 3)
    go(c, 1)
    wave, _ = run(c, int(period * 80), feed=pkt, e_tx=1)
    data, eop = usb_decode(wave, period)
    assert data == pkt and eop and not c.engines[1].trapped
    rx = bytes([SYNC, 0x2D, 0x00, 0x10])
    assert c.load(1, RX_ONCE)
    c.write_reg(R.eng(1, "PC"), 0)
    go(c, 1)
    wave = [LS["J"]] * 50 + usb_wave(usb_symbols(rx), period)
    _, got = run(c, len(wave) + 200, wave_in=wave, e_rx=1)
    assert bytes(got) == rx[1:]


# ------------------------------------------------------------------ other line codes
def manchester(bits, period, idle=0):
    """IEEE 802.3: 1 = low then high, 0 = high then low; per-cycle levels."""
    out = []
    for k, b in enumerate(bits):
        for t in range(round(k * period), round((k + 1) * period)):
            first = t < round((k + 0.5) * period)
            out.append((1 - b) if first else b)
    return out


def can_stuff(bits, n=5):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == n:
            out.append(1 - b)
            run, last = 1, 1 - b
    return out


TX1 = [PULL(), OUT(4, 16), PULL(blk=0), JMPF(3, 5), JMP(0, 1), CODEC(2), WAIT(1, 3, 3),
       SYS(1)]
RX1 = [CODEC(0), IN(4, 16), JMPF(3, 4), JMP(0, 1), SYS(1)]
SHIFT16 = R.shiftctrl(push_thresh=16, autopush=1, in_right=1, out_right=1)


def single_ended(c, e, coding, period, tx_pin, rx_pin, **kw):
    c.write_reg(R.eng(e, "CDC_CTRL"), ctrl(coding, **kw))
    c.write_reg(R.eng(e, "CDC_BITP"), bitp(period))
    c.write_reg(R.eng(e, "CDC_PINS"), tx_pin | rx_pin << 5)


def test_manchester_tx_matches_ieee_and_loops_back():
    """Engine 0 sends on G2, engine 1 receives on G3 (wired here); the first bit is 1 so
    that the first edge from the idle-low line is a mid-bit edge (13.4)."""
    words = [0x5A0F | 1, 0x8001, 0xFFFF, 0x0000 | 1]
    c = codec_chip()
    setup(TX1, e=0, chip=c, start=False, SHIFTCTRL=SHIFT16)
    setup(RX1, e=1, chip=c, start=False, SHIFTCTRL=SHIFT16)
    single_ended(c, 0, 2, 20, 2, 0, idle_drive=1)
    single_ended(c, 1, 2, 20, 0, 3)
    owner(c, 2, 2)
    go(c, 1)
    go(c, 0)
    feed, wave, got, line = list(words), [], [], 0
    for _ in range(20 * 16 * 6):
        if feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(0, line << 3)
        line = (o["uio_out"] >> 2) & 1
        wave.append(line)
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
    assert got == words
    bits = [(w >> i) & 1 for w in words for i in range(16)]
    t0 = wave.index(1) - 10                           # first edge is the middle of bit 0
    ref = manchester(bits, 20)
    assert wave[t0:t0 + len(ref)] == ref


def test_nrz_equal_stuffing_can_style():
    """NRZ, a stuff bit after five equal bits (both polarities), idle high (recessive)."""
    words = [0x0000, 0xFFFF, 0x0F0F, 0x1234]
    c = codec_chip()
    setup(TX1, e=0, chip=c, start=False, SHIFTCTRL=SHIFT16)
    setup(RX1, e=1, chip=c, start=False, SHIFTCTRL=SHIFT16)
    kw = dict(stuff_n=5, equal=1, idle_drive=1, idle_level=1)
    single_ended(c, 0, 0, 16, 2, 0, **kw)
    single_ended(c, 1, 0, 16, 0, 3, **kw)
    c.write_reg(R.eng(1, "CDC_SMASK"), 0)
    owner(c, 2, 2)
    go(c, 1)
    go(c, 0)
    # the receiver starts at the first falling edge, so the first data bit must be 0
    feed, wave, got, line = list(words), [], [], 1
    for _ in range(16 * 16 * 7):
        if feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(0, line << 3)
        line = (o["uio_out"] >> 2) & 1 if o["uio_oe"] >> 2 & 1 else 1
        wave.append(line)
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
    # NRZ has no end of frame: the idle line then reads as more bits (CAN ends a frame
    # with a stuff violation for exactly this reason), so only the frame is compared
    assert got[:len(words)] == words
    bits = can_stuff([(w >> i) & 1 for w in words for i in range(16)])
    t0 = wave.index(0)
    sampled = [wave[t0 + 8 + 16 * k] for k in range(len(bits))]
    assert sampled == bits
