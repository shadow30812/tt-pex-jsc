"""Flexibility case study: NEC infrared firmware (nec_tx, nec_rx) on pexsim, checked against the
independent reference in nec_ref.py (docs/case_study.md)."""

import pytest

import nec_ref
from helpers import firmware, install, owner
from pexsim import Chip
from pexsim import regs as R

LED = 14            # G14 = uo_out[3]
RX = 9              # G9 = ui_in[4]


def tx_chip(clkdiv=1, period=0):
    c = Chip()
    install(c, 0, firmware("nec_tx"), CLKDIV_INT=clkdiv, TMR_RELOAD0=period)
    owner(c, LED, 2)
    return c


def words(addr, cmd):
    return [addr | (~addr & 0xFF) << 8, cmd | (~cmd & 0xFF) << 8]


def run_tx(c, frames, cycles):
    """Feed TXFIFO, return the LED pad waveform (one sample per cycle) and IRQ-0 cycles."""
    data = [w for f in frames for w in words(*f)]
    pad, done = [], []
    for i in range(cycles):
        if data and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), data.pop(0))
        pad.append((c.step(0, 0)["uo_out"] >> 3) & 1)
        if c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1:
            c.write_reg(R.GLOBAL["IRQ_FLAGS"], 1)
            if not done or i - done[-1] > 2:     # a set in flight can land after the clear
                done.append(i)
    assert not data
    return pad, done


@pytest.mark.parametrize("frames", [[(0x00, 0x45)], [(0x04, 0x08), (0xFF, 0x00), (0xA5, 0x3C)]])
def test_nec_tx_decodes(frames):
    c = tx_chip(period=192 * 63)               # 108 ms frame period
    # one sample per tick = 1/114 kHz; frame <= 16+8+32*4+1 = 153 T of 63 ticks
    pad, done = run_tx(c, frames, 192 * 63 * len(frames))
    tick_us = 1e6 / (3 * nec_ref.CARRIER_HZ)
    env = nec_ref.demodulate(pad, 3)
    got = [nec_ref.decode_levels(f, tick_us, tol=0.02) for f in nec_ref.split_frames(env, 20 * 63)]
    assert got == [("frame", a, cmd) for a, cmd in frames]
    assert len(done) == len(frames)


def test_nec_tx_carrier():
    c = tx_chip()
    pad, _ = run_tx(c, [(0x12, 0x34)], 2000)
    first = pad.index(1)
    leader = pad[first:first + 16 * 63 - 3]
    assert leader == [1, 0, 0] * (len(leader) // 3) + [1, 0, 0][:len(leader) % 3]   # 38 kHz, duty 1/3


def test_nec_tx_idle_off():
    c = tx_chip()
    pad, done = run_tx(c, [], 500)
    assert not any(pad) and not done


def rx_chip(clkdiv=1):
    c = Chip()
    install(c, 1, firmware("nec_rx"), CLKDIV_INT=clkdiv)
    return c


def drive_rx(c, levels, cyc_per_sample=1):
    got, irq, last = [], [], 0
    for v in levels:
        for _ in range(cyc_per_sample):
            c.step(v << 4, 0)
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
        f = c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 3
        if f:
            c.write_reg(R.GLOBAL["IRQ_FLAGS"], f)
            if f != last:                        # a set in flight can land after the clear
                irq.append(f)
        last = f
    return got, irq


@pytest.mark.parametrize("stretch", [0.9, 1.0, 1.1])
def test_nec_rx_reference_waveform(stretch):
    # receiver module output sampled every tick (T/16), with the whole frame stretched +-10 %
    c = rx_chip()
    seg = []
    for a, cmd in [(0x04, 0x08), (0x00, 0xFF), (0x5A, 0x81)]:
        seg += nec_ref.envelope(a, cmd) + [(0, 40 * nec_ref.T_US)]
    seg += nec_ref.envelope(repeat=True)
    seg = [(b, d * stretch) for b, d in seg]
    got, irq = drive_rx(c, nec_ref.receiver_output(seg, nec_ref.T_US / 16))
    assert got == words(0x04, 0x08) + words(0x00, 0xFF) + words(0x5A, 0x81)
    assert irq == [1, 1, 1, 2]


def test_nec_rx_ignores_short_glitch():
    c = rx_chip()
    lv = [1] * 50 + [0] * 40 + [1] * 200              # 2.5 T low: not a leader
    lv += nec_ref.receiver_output(nec_ref.envelope(0x10, 0x20), nec_ref.T_US / 16)
    got, irq = drive_rx(c, lv)
    assert got == words(0x10, 0x20) and irq == [1]


def test_nec_tx_to_rx_through_receiver_model():
    # Both engines on one chip, as on silicon: TX tick = T/63, RX tick = T/16. With CLKDIV 16
    # (TX) and 63 (RX) both see T = 1008 cycles. The receiver module is modelled in Python:
    # envelope of the LED pad, inverted, into RX.
    c = Chip()
    install(c, 0, firmware("nec_tx"), CLKDIV_INT=16)
    install(c, 1, firmware("nec_rx"), CLKDIV_INT=63)
    owner(c, LED, 2)
    data = words(0xC3, 0x7E)
    for w in data:
        c.write_reg(R.eng(0, "TXFIFO"), w)
    hist, got, lv = [], [], 1
    for i in range(160 * 1008):
        o = c.step(lv << 4, 0)
        hist.append((o["uo_out"] >> 3) & 1)
        lv = 0 if any(hist[-3 * 16 - 2:]) else 1     # burst if the LED blinked in the last period
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
    assert got == data


def test_nec_tx_repeat_code():
    c = tx_chip(period=192 * 63)
    data = words(0x20, 0x10) + [0]               # a frame, then a repeat code
    pad, done = [], []
    for i in range(3 * 192 * 63):
        if data and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), data.pop(0))
        pad.append((c.step(0, 0)["uo_out"] >> 3) & 1)
    env = nec_ref.demodulate(pad, 3)
    tick_us = 1e6 / (3 * nec_ref.CARRIER_HZ)
    got = [nec_ref.decode_levels(f, tick_us, tol=0.02) for f in nec_ref.split_frames(env, 20 * 63)]
    assert got == [("frame", 0x20, 0x10), ("repeat",)]
    starts = [i for i in range(1, len(env)) if env[i] and not any(env[max(0, i - 20 * 63):i])]
    assert len(starts) == 2 and abs(starts[1] - starts[0] - 192 * 63) <= 4   # 108 ms period


def rx_margin(stretches):
    ok = []
    for s in stretches:
        c = rx_chip()
        seg = []
        for a, cmd in [(0x00, 0xFF), (0xA5, 0x5A)]:
            seg += nec_ref.envelope(a, cmd) + [(0, 40 * nec_ref.T_US)]
        seg += nec_ref.envelope(repeat=True)
        got, irq = drive_rx(c, nec_ref.receiver_output([(b, d * s) for b, d in seg],
                                                       nec_ref.T_US / 16))
        ok.append(got == words(0x00, 0xFF) + words(0xA5, 0x5A) and irq == [1, 1, 2])
    return ok


def test_nec_rx_timing_margin():
    # the whole waveform 20 % slow or fast (receiver modules and remotes drift a few %)
    assert all(rx_margin([0.8, 0.85, 0.9, 0.95, 1.05, 1.1, 1.15, 1.2]))


def test_nec_rx_on_a_uio_pin():
    # the demo board's nec_rx demo (sw/host/board_tt.py) moves the input to G0 = uio[0]
    prog = firmware("nec_rx")
    cfg = dict(prog.config)
    cfg["PINCTRL0"] = cfg["PINCTRL0"] & ~31
    cfg["EXECCTRL"] = cfg["EXECCTRL"] & ~(31 << 5)
    c = Chip()
    install(c, 1, prog, **cfg)                       # cfg overrides prog.config
    got = []
    for v in nec_ref.receiver_output(nec_ref.envelope(0x33, 0xCC), nec_ref.T_US / 16):
        c.step(0, v)
        while c.engines[1].rx.q:
            got.append(c.read_reg(R.eng(1, "RXFIFO")))
    assert got == words(0x33, 0xCC)
