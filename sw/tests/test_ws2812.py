"""WS2812 LED firmware (sw/firmware/ws2812.pex) on pexsim, checked against the datasheet-only
reference receiver in ws2812_ref.py."""

import pytest

import ws2812_ref as ref
from helpers import firmware, install, owner
from pexsim import Chip
from pexsim import regs as R

DATA = 14            # G14 = uo_out[3]


def words(leds):
    """[(r, g, b)] -> TX words: 24 bits per LED in G R B order, 12 bits per word in [15:4]."""
    out = []
    for r, g, b in leds:
        v = g << 16 | r << 8 | b
        out += [(v >> 12) << 4, (v & 0xFFF) << 4]
    return out


def clkdiv(fclk):
    d = fclk / 8e6
    return int(d), round((d - int(d)) * 256)


def chip(fclk):
    i, f = clkdiv(fclk)
    c = Chip()
    install(c, 0, firmware("ws2812"), CLKDIV_INT=i, CLKDIV_FRAC=f, PINCTRL1=R.pinctrl1(ss_base=DATA))
    owner(c, DATA, 2)
    return c


def run(c, frames, fclk, gap_us=80):
    """Send each frame, keeping the FIFO topped up, then let the line rest gap_us."""
    wave = []
    for leds in frames:
        data = words(leds)
        while data or c.engines[0].tx or c.engines[0].osr_cnt < 12:
            if data and len(c.engines[0].tx) < 4:
                c.write_reg(R.eng(0, "TXFIFO"), data.pop(0))
            wave.append((c.step(0, 0)["uo_out"] >> 3) & 1)
            if len(wave) > 10_000_000:
                raise AssertionError("stuck")
        for _ in range(int(gap_us * fclk / 1e6)):
            wave.append((c.step(0, 0)["uo_out"] >> 3) & 1)
    return wave


@pytest.mark.parametrize("fclk", [25e6, 37e6, 50e6])
def test_ws2812_colours_meet_datasheet_timing(fclk):
    leds = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (0x12, 0x34, 0x56), (0xA5, 0x5A, 0xFF)]
    wave = run(chip(fclk), [leds], fclk)
    frames = ref.decode(wave, 1e9 / fclk)      # raises if any pulse is outside the datasheet
    assert len(frames) == 1
    assert ref.colours(frames[0]) == leds


def test_ws2812_line_low_until_data_and_two_frames():
    fclk = 37e6
    c = chip(fclk)
    idle = [(c.step(0, 0)["uo_out"] >> 3) & 1 for _ in range(2000)]
    assert not any(idle)                         # no stray pulse before the first word
    a, b = [(1, 2, 3), (4, 5, 6)], [(250, 128, 7)]
    frames = ref.decode(run(c, [a, b], fclk), 1e9 / fclk)
    assert [ref.colours(f) for f in frames] == [a, b]


def test_ws2812_reference_rejects_bad_timing():
    # the reference must fail a waveform the LED would misread: 0-bits with 600 ns highs
    ns = 25
    bad = ([1] * 24 + [0] * 26) * 24 + [0] * 3000
    with pytest.raises(ValueError):
        ref.decode(bad, ns)
    good = ([1] * 16 + [0] * 34) * 24 + [0] * 3000
    assert ref.colours(ref.decode(good, ns)[0]) == [(0, 0, 0)]
