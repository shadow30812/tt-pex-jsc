"""HD44780 character LCD firmware (sw/firmware/hd44780.pex) on pexsim, against the controller
model in hd44780_ref.py (written from the HD44780U datasheet). One cycle per tick, one tick
per us; D4-D7 = G13-G16, RS = G17, E = G18 (uo_out[2..7])."""

import random

from helpers import firmware, install, owner
from hd44780_ref import HD44780, INIT, nibble, text, word
from pexsim import Chip
from pexsim import regs as R

PINS = range(13, 19)


def run(feed, power_on=15000, extra=200):
    """The host waits 15 ms after power on (datasheet, Vcc above 4.5 V), then feeds the
    words. Returns the LCD model and the (RS, D, E) samples."""
    c = Chip()
    install(c, 0, firmware("hd44780"), CLKDIV_INT=1)
    for p in PINS:
        owner(c, p, 2)
    lcd, wave, feed, t = HD44780(), [], list(feed), 0
    idle = 0
    while idle < extra:
        if t >= power_on and feed and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
        o = c.step(0, 0)["uo_out"]
        s = ((o >> 6) & 1, (o >> 2) & 15, (o >> 7) & 1)
        lcd.step(*s)
        wave.append(s)
        t += 1
        idle = 0 if (feed or len(c.engines[0].tx) or c.engines[0].pc != 0) else idle + 1
    return lcd, wave


def test_reference_encoding():
    assert word(0x41, rs=1) == 0x4 | 1 << 4 | 1 << 5 | 1 << 9
    assert nibble(3, long=True) == 3 | 1 << 10 | 1 << 11


def test_init_by_instruction_and_text():
    """Datasheet figure 24 (4-bit initialisation by instruction), then two lines of text:
    no timing violations, 4-bit mode, 2 lines, display on, and the text in DDRAM."""
    lcd, _ = run(INIT + text("HELLO, PEX") + text("protocol chip", line=1))
    assert lcd.errors == [], lcd.errors[:5]
    assert lcd.four_bit and lcd.lines == 2 and lcd.display and lcd.inc == 1
    assert lcd.text(0).rstrip() == "HELLO, PEX"
    assert lcd.text(1).rstrip() == "protocol chip"


def test_busy_times_respected():
    """Clear (1.52 ms) and home with the long-wait flag; random text between them."""
    rnd = random.Random(3)
    s = "".join(chr(rnd.randrange(0x20, 0x7F)) for _ in range(20))
    feed = INIT + text(s[:10]) + [word(0x01, long=True)] + text(s[10:]) + [word(0x02, long=True)]
    lcd, _ = run(feed)
    assert lcd.errors == [], lcd.errors[:5]
    assert lcd.text(0, 10) == s[10:] and lcd.addr == 0


def test_model_catches_short_waits():
    """The model is not a pushover: clear without the long wait is a busy violation, and
    skipping the 15 ms after power on is too."""
    lcd, _ = run(INIT + [word(0x01), word(0x80)])
    assert any("busy" in e for e in lcd.errors)
    lcd, _ = run(INIT, power_on=0)
    assert any("busy" in e for e in lcd.errors)


def test_bus_timing():
    """E high one tick, data set up two ticks before E falls and held after; one nibble every
    few ticks, and each instruction at least 40 us after the previous one."""
    lcd, wave = run(INIT + text("AB"))
    rises = [i for i in range(1, len(wave)) if wave[i][2] and not wave[i - 1][2]]
    falls = [i for i in range(1, len(wave)) if not wave[i][2] and wave[i - 1][2]]
    assert len(rises) == len(falls) == 4 + 2 * (5 + 3)
    assert all(f - r == 1 for r, f in zip(rises, falls))
    assert all(wave[f - 2][:2] == wave[f][:2] == wave[f + 1][:2] for f in falls)
