"""SDI-12 data recorder firmware (sw/firmware/sdi12.pex) on pexsim, against the sensor model
in sdi12_ref.py (written from the SDI-12 specification). Four cycles per tick, 32 cycles per
bit; one data line on G0 with the inversion in PIN_INV."""

import random

import pytest

from helpers import firmware, install, owner
from pexsim import Chip
from pexsim import regs as R
from sdi12_ref import IDENT, Sensor, answer, char_bits, parity, words

LINE = 0
P = 32                                  # cycles per bit: 8 ticks of CLKDIV_INT 4
TIMEOUT = int(20 * 1.2 * P)             # 20 ms


def test_reference_characters():
    """'0' = 0x30: start (high), 0000110 LSB first as levels 1111001, parity 0 (high), stop."""
    assert char_bits(ord("0")) == [1, 1, 1, 1, 1, 0, 0, 1, 1, 0]
    assert parity(ord("!")) == 0 and parity(ord("?")) == 0 and parity(ord("M")) == 0 and parity(ord("I")) == 1


def run(cmds, sensors, trace=None):
    """The recorder sends each (command, break) in turn and waits for the end marker; a
    sensor's bit period may be off. Returns the answers and IRQs; `trace` collects
    (line, recorder drives) per cycle."""
    c = Chip()
    install(c, 0, firmware("sdi12"), CLKDIV_INT=4, TMR_RELOAD0=TIMEOUT)
    c.write_reg(R.GLOBAL["PIN_INV_LO"], 1 << LINE)
    owner(c, LINE, 2)
    got, cur, irqs, seen, last = [], [], 0, 0, 0
    for n, (cmd, brk) in enumerate(cmds):
        feed = words(cmd, brk)
        for _ in range(int(400 * 1.2 * P)):            # 400 ms per command at most
            if feed and len(c.engines[0].tx) < 4:
                c.write_reg(R.eng(0, "TXFIFO"), feed.pop(0))
            o = c.step(0, seen << LINE)
            drives = (o["uio_oe"] >> LINE) & 1
            line = (o["uio_out"] >> LINE) & 1 if drives else 0
            for s in sensors:                            # a driving sensor wins only if the
                if s.drive is not None and not drives:  # recorder lets go (the model flags
                    line = s.drive                       # a collision)
            for s in sensors:
                s.step(line, drives)
            seen = line
            if trace is not None:
                trace.append((line, drives))
            while c.engines[0].rx.q:
                w = c.read_reg(R.eng(0, "RXFIFO"))
                cur.append(w)
                if w == 0:
                    got.append(answer(cur))
                    cur = []
            f = c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 32       # a set just before the clear
            if f:                                            # lands one cycle later: count
                c.write_reg(R.GLOBAL["IRQ_FLAGS"], 32)       # rising edges only
                irqs += not last
            last = f
            if len(got) == n + 1 and irqs == n + 1:
                break
    return got, irqs


def test_measurement_sequence():
    """A recorder's normal cycle with sensor 0: break + "0!", then "0I!", "0M!" and "0D0!"
    (no break needed within 87 ms of the last activity), every answer checked."""
    s = Sensor(P, rnd=random.Random(1))
    cmds = [("0!", True), ("0I!", False), ("0M!", False), ("0D0!", False)]
    got, irqs = run(cmds, [s])
    assert s.errors == [], s.errors[:3]
    assert s.commands == ["0!", "0I!", "0M!", "0D0!"]
    assert got == [("0\r\n", True), ("0" + IDENT + "\r\n", True), ("00012\r\n", True),
                   ("0+1.23-4.56\r\n", True)]
    assert irqs == 4


def test_address_query_and_two_sensors():
    """"?!" to a single sensor at address 3; then two sensors on the bus, only the
    addressed one answers (the other goes back to standby, so the next command needs a
    break)."""
    s = Sensor(P, addr="3", rnd=random.Random(2))
    got, _ = run([("?!", True)], [s])
    assert got == [("3\r\n", True)] and s.errors == []
    a, b = Sensor(P, addr="1", rnd=random.Random(3)), Sensor(P, addr="2", values="+9.9")
    got, _ = run([("2D0!", True), ("1!", True)], [a, b])
    assert got == [("2+9.9\r\n", True), ("1\r\n", True)]
    assert a.errors == b.errors == []


def test_no_sensor_times_out():
    """Nobody at address 5: the end marker alone after the timeout, and IRQ 5."""
    got, irqs = run([("5!", True)], [Sensor(P, addr="0")])
    assert got == [("", True)] and irqs == 1


@pytest.mark.parametrize("skew", [-0.02, 0.02])
def test_sensor_clock_tolerance(skew):
    """A sensor whose bit rate is 2 % off still gets understood."""
    s = Sensor(P * (1 + skew), rnd=random.Random(4))
    got, _ = run([("0D0!", True)], [s])
    assert got == [("0+1.23-4.56\r\n", True)]


def test_break_and_marking_lengths():
    """The waveform itself: the break is at least 12 ms of spacing and the marking after it at
    least 8.33 ms (the sensor model would complain), every bit 32 cycles."""
    s = Sensor(P, rnd=random.Random(5))
    run([("0!", True)], [s])
    assert s.errors == [] and s.commands == ["0!"]


def test_model_catches_bad_recorders():
    """The sensor model on hand-made waveforms: marking after the break under 8.33 ms is
    flagged, and so is a recorder that keeps driving the line into the answer."""
    from sdi12_ref import wave
    ms = 1.2 * P
    for marking, holds, bad in [(9.0, False, False), (5.0, False, True), (9.0, True, True)]:
        s = Sensor(P, rnd=random.Random(6))
        line = [1] * int(12.5 * ms) + [0] * int(marking * ms) + wave("0!", P)
        line += [0] * int(30 * ms)
        n = len(line) - int(30 * ms)
        for t, lv in enumerate(line):
            drives = t < n or holds
            s.step(s.drive if s.drive is not None and not drives else lv, drives)
        assert bool(s.errors) == bad, (marking, holds, s.errors)
