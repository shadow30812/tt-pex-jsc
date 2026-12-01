"""TM1637 display driver firmware (sw/firmware/tm1637.pex) on pexsim, against the TM1637
model in tm1637_ref.py (written from the datasheet). One cycle per tick, one tick per us."""

from helpers import firmware, go, install, owner
from pexsim import Chip
from pexsim import regs as R
from tm1637_ref import FONT, TM1637, words

CLK, DIO = 2, 3


def driver():
    c = Chip()
    install(c, 0, firmware("tm1637"), start=False, CLKDIV_INT=1)
    c.write_reg(R.GLOBAL["PIN_OD"], 1 << CLK | 1 << DIO)
    go(c, 0)
    c.step(0, 0)                                   # the first instruction releases both lines
    owner(c, CLK, 2)
    owner(c, DIO, 2)
    return c


def run(c, transactions, display=True, cycles=None):
    """Bus: wired-AND of the chip and the TM1637 model, seen by the chip one cycle late.
    Returns the model, the RX words (ACK bits), the IRQ-3 count and the (CLK, DIO) samples."""
    tm = TM1637() if display else None
    feed = words(transactions)
    cycles = cycles or 140 * len(feed) + 200
    got, wave, irq, last, seen = [], [], 0, False, (1, 1)
    for _ in range(cycles):
        if feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(0, seen[0] << CLK | seen[1] << DIO)
        clk = 0 if (o["uio_oe"] >> CLK) & 1 else 1
        dio = 0 if (o["uio_oe"] >> DIO) & 1 else 1
        if tm:
            dio &= tm.drive                         # the wired-AND, then the model looks at it
            tm.step(clk, dio)
        seen = (clk, dio)
        wave.append(seen)
        while c.engines[0].rx.q:
            got.append(c.read_reg(R.eng(0, "RXFIFO")))
        f = bool(c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 8)
        if f:
            c.write_reg(R.GLOBAL["IRQ_FLAGS"], 8)
            irq += not last
        last = f
    assert not feed
    return tm, got, irq, wave


SHOW_1234 = [[0x40], [0xC0] + [FONT[d] for d in (1, 2, 3, 4)], [0x8F]]


def test_display_1234():
    tm, got, irq, _ = run(driver(), SHOW_1234)
    assert tm.errors == []
    assert tm.log == SHOW_1234
    assert tm.ram[:4] == [FONT[d] for d in (1, 2, 3, 4)]
    assert tm.on and tm.brightness == 7
    assert got == [0, 0, 0] and irq == 3              # every byte acknowledged


def test_fixed_address_and_brightness():
    tx = [[0x44], [0xC5, FONT[9]], [0x44], [0xC0, FONT[0]], [0x8A]]
    tm, got, _, _ = run(driver(), tx)
    assert tm.errors == [] and tm.ram == [FONT[0], 0, 0, 0, 0, FONT[9]]
    assert tm.on and tm.brightness == 2 and got == [0] * 5


def test_no_display_gives_nacks():
    _, got, irq, _ = run(driver(), SHOW_1234, display=False)
    assert got == [0b1, 0b11111, 0b1] and irq == 3


def test_bus_timing():
    """100 kHz clock inside a byte (10 ticks per clock; the ninth, ACK clock and the gap to the
    next byte are longer, which a clocked bus allows), DIO changes only while CLK is low except
    at START and STOP, and stays put for 2 us before each rising edge."""
    _, _, _, wave = run(driver(), SHOW_1234[:2])
    rises = [t for t in range(1, len(wave)) if wave[t][0] and not wave[t - 1][0]]
    gaps = [b - a for a, b in zip(rises, rises[1:])]
    n_bytes = sum(map(len, SHOW_1234[:2]))
    assert gaps.count(10) == 8 * n_bytes              # 8 data clocks and the ACK clock per byte
    assert min(gaps) >= 10
    for t in rises:
        assert wave[t - 1][1] == wave[t - 2][1] == wave[t][1]
    moves = [t for t in range(1, len(wave)) if wave[t][1] != wave[t - 1][1]
             and wave[t][0] and wave[t - 1][0]]
    assert len(moves) == 4                             # START and STOP, twice
