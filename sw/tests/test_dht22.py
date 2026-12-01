"""DHT22 reader firmware (sw/firmware/dht22.pex) on pexsim, against the sensor model in
dht22_ref.py (written from the AM2302 datasheet). One cycle per tick, one tick per us."""

import random

import pytest

from dht22_ref import T_BE, Sensor, frame, parse
from helpers import firmware, go, install, owner
from pexsim import Chip
from pexsim import regs as R

PIN = 2                     # G2 = uio[2], open drain


def test_reference_datasheet_example():
    """The datasheet's example: 65.2 %RH, 35.1 degC, checksum 0xEE."""
    bits = frame(652, 351)
    assert "".join(map(str, bits)) == "0000001010001100" "0000000101011111" "11101110"
    assert frame(652, -101)[16:32] == [int(b) for b in f"{0x8065:016b}"]


def reader(timeout=1000):
    c = Chip()
    install(c, 0, firmware("dht22"), start=False, CLKDIV_INT=1, TMR_RELOAD0=timeout)
    c.write_reg(R.GLOBAL["PIN_OD"], 1 << PIN)
    go(c, 0)
    c.step(0, 0)                                   # the first instruction releases the line
    owner(c, PIN, 2)
    return c


def read(c, sensor, cycles=7000):
    """Host asks for one reading; returns the RX words, the IRQ count and the line samples."""
    c.write_reg(R.eng(0, "TXFIFO"), 1)
    got, line, irq, last, seen = [], [], 0, False, 1
    for _ in range(cycles):
        o = c.step(0, seen << PIN)                 # the pad sees last cycle's line, as on a
        chip_low = (o["uio_oe"] >> PIN) & 1 and not (o["uio_out"] >> PIN) & 1   # board
        lv = 0 if chip_low else 1
        drv = sensor.step(lv) if sensor else 1
        seen = lv & drv
        line.append(seen)
        while c.engines[0].rx.q:
            got.append(c.read_reg(R.eng(0, "RXFIFO")))
        f = bool(c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 4)
        if f:
            c.write_reg(R.GLOBAL["IRQ_FLAGS"], 4)
            irq += not last
        last = f
    return got, irq, line


@pytest.mark.parametrize("rh,t", [(652, 351), (0, 0), (1000, -400), (473, -101), (999, 800)])
def test_reading_random_timing(rh, t):
    rnd = random.Random(rh * 1000 + t)
    s = Sensor(frame(rh, t), rnd.randint)
    got, irq, _ = read(reader(), s)
    assert s.starts == 1 and irq == 1
    assert parse(got) == (rh, t, True)


@pytest.mark.parametrize("edge", [0, 1])
def test_reading_timing_corners(edge):
    """Every duration at the datasheet minimum, then every one at the maximum."""
    s = Sensor(frame(555, -55), lambda lo, hi: (lo, hi)[edge])
    got, irq, _ = read(reader(), s)
    assert parse(got) == (555, -55, True) and irq == 1


def test_start_signal_length():
    s = Sensor(frame(1, 2), random.Random(1).randint)
    _, _, line = read(reader(), s)
    low = line.index(0)
    width = line.index(1, low) - low
    assert T_BE[0] <= width <= T_BE[1] and 1000 <= width <= 1010


def test_checksum_error_seen_by_host():
    bits = frame(600, 250)
    bits[-1] ^= 1
    got, _, _ = read(reader(), Sensor(bits, random.Random(2).randint))
    assert parse(got)[2] is False


def test_no_sensor():
    got, irq, _ = read(reader(), None, cycles=3000)
    assert got == [0xFFFF] and irq == 1


def test_two_readings():
    c = reader()
    rnd = random.Random(3)
    for rh, t in [(400, 215), (410, -3)]:
        got, irq, _ = read(c, Sensor(frame(rh, t), rnd.randint))
        assert parse(got) == (rh, t, True) and irq == 1
