"""logic_analyzer.pex on the model: every change on 8 pins recorded as (TSTAMP, levels).

The bench knows when it moved each pad, so it checks the records against that: same levels,
time stamps a constant offset after the pad change, nothing lost, nothing invented.
"""
import random

from helpers import firmware, install, owner
from test_e2e import I2CTarget
from pexsim import Chip
from pexsim import regs as R

OFFSET = 4           # pad change -> TSTAMP value read (2 cycles input sync, WAIT, SNAP)
# the levels in a record are the pads 1 cycle before its TSTAMP (IN pins is one tick later,
# and pins are seen 2 cycles late)


def sniffer(e=0, in_base=8, chip=None):
    c = chip or Chip()
    install(c, e, firmware("logic_analyzer"), CLKDIV_INT=1,
            PINCTRL0=R.pinctrl0(in_base=in_base))
    return c


def drain(c, e, out):
    while c.engines[e].rx.q:
        out.append(c.read_reg(R.eng(e, "RXFIFO")))


def records(words):
    assert len(words) % 2 == 0
    return [(words[i], words[i + 1]) for i in range(0, len(words), 2)]


def drive(c, levels_at, cycles, read=lambda t: True):
    """levels_at: {cycle: 5-bit level of G8..G12}. Returns the words read and the pad history."""
    words, lv, hist = [], 0b11111, []
    for t in range(cycles):
        lv = levels_at.get(t, lv)
        hist.append((c.tstamp, lv))
        c.step(lv << 3, 0)                      # G8..G12 = ui_in[3..7]
        if read(t):
            drain(c, 0, words)
    return words, hist


def unwrap(stamps):
    out, hi, prev = [], 0, None
    for s in stamps:
        if prev is not None and s < prev:
            hi += 1 << 16
        out.append(hi + s)
        prev = s
    return out


def test_records_every_change_with_exact_times():
    rng = random.Random(1)
    t, lv, changes = 40, 0b11111, {}
    for _ in range(60):
        t += rng.randrange(6, 400)
        lv ^= 1 << rng.randrange(5)
        changes[t] = lv
    c = sniffer()
    start = c.tstamp
    words, _ = drive(c, changes, t + 50)
    rec = records(words)
    assert rec[0][1] == 0b11111                 # the starting levels
    got = rec[1:]
    assert [w for _, w in got] == list(changes.values())
    stamps = unwrap([start] + [s for s, _ in rec])[2:]      # the change records
    assert stamps == [start + k + OFFSET for k in changes]


def test_tstamp_wraps_and_host_unwraps():
    changes = {100 + 9000 * k: (0b11110 if k % 2 == 0 else 0b11111) for k in range(20)}
    c = sniffer()
    start = c.tstamp
    words, _ = drive(c, changes, 100 + 9000 * 20)
    stamps = unwrap([start] + [s for s, _ in records(words)])[2:]
    assert max(stamps) - min(stamps) > 1 << 16            # crossed a wrap
    assert stamps == [start + k + OFFSET for k in changes]


def test_changes_closer_than_the_loop_merge_but_never_lie():
    # two pins 2 cycles apart: one or two records, the last one with both changes
    for gap in range(0, 8):
        c = sniffer()
        words, hist = drive(c, {50: 0b11110, 50 + gap: 0b11100}, 120)
        rec = records(words)[1:]
        assert rec and rec[-1][1] == 0b11100
        assert len(rec) == (2 if gap >= 5 else len(rec))
        pad_at = dict(hist)
        for s, lv in rec:                                  # each record = the pads then
            assert pad_at[s - 1] == lv


def test_host_falling_behind_gives_gaps_not_errors():
    rng = random.Random(3)
    t, lv, changes = 40, 0b11111, {}
    for _ in range(40):
        t += rng.randrange(6, 30)
        lv ^= 1 << rng.randrange(5)
        changes[t] = lv
    c = sniffer()
    words, hist = drive(c, changes, t + 400, read=lambda t: t % 200 == 0 or t > 1400)
    rec = records(words)
    assert 1 < len(rec) < 41                               # some records lost to the stall ...
    pad_at = {}
    for s, v in hist:
        pad_at[s] = v
    for s, v in rec[1:]:                                   # ... but every one is true
        assert pad_at[(s - 1) & 0xFFFF] == v
    assert rec[-1][1] == lv                                 # and it catches up


def decode_i2c(rec):
    """Bytes from the records of SDA (bit 0) and SCL (bit 1): a bit on each SCL rise."""
    out, bits, prev = [], [], (1, 1)
    for _, v in rec:
        sda, scl = v & 1, v >> 1 & 1
        if prev[1] and scl and prev[0] and not sda:
            bits = []                                      # START
        elif not prev[1] and scl:
            bits.append(sda)
            if len(bits) == 9:                             # 8 data + ACK
                out.append((sum(b << (7 - i) for i, b in enumerate(bits[:8])), bits[8]))
                bits = []
        prev = (sda, scl)
    return out


def test_sniffs_an_i2c_write_on_the_same_chip():
    # engine 0 writes 0xA0 0x5A 0x01 over G0/G1; engine 1 records G0..G7; the host decodes
    t = I2CTarget(0x50)
    c = Chip()
    install(c, 0, firmware("i2c_write"))
    c.write_reg(R.GLOBAL["PIN_OD"], 0b11)
    sniffer(e=1, in_base=0, chip=c)
    c.step(0, 0b11)
    owner(c, 0, 2)
    owner(c, 1, 2)
    for w in [0xA0 << 8, 0x5A << 8, 0x01 << 8 | 0x80]:
        c.write_reg(R.eng(0, "TXFIFO"), w)
    words = []
    for cyc in range(5000):
        p = c.pins
        drv = [(p.uio_out >> i) & 1 if (p.uio_oe >> i) & 1 else 1 for i in (0, 1)]
        t.update(drv[1], drv[0] & t.sda_drive, cyc)
        sda, scl = drv[0] & t.sda_drive, drv[1]
        c.step(0, sda | scl << 1 | 0b11111100)            # G2..G7 idle high
        drain(c, 1, words)
    assert t.bytes == [0xA0, 0x5A, 0x01]
    assert decode_i2c(records(words)) == [(0xA0, 0), (0x5A, 0), (0x01, 0)]   # all ACKed
