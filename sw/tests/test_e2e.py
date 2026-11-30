"""End-to-end: sw/firmware programs assembled with pexasm and run on pexsim."""

import pytest

from helpers import firmware, install, owner
from pexsim import Chip
from pexsim import regs as R

TX_PIN = 13          # G13 = uo_out[2]


def uart_tx_chip(clkdiv_int, clkdiv_frac=0, pin=TX_PIN):
    prog = firmware("uart_tx")
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=clkdiv_int, CLKDIV_FRAC=clkdiv_frac,
            PINCTRL0=R.pinctrl0(out_base=pin, out_count=1), PINCTRL1=R.pinctrl1(ss_base=pin))
    owner(c, pin, 2)
    return c


def run_feeding(c, data, cycles, e=0, wave_bit=None, ui_in=0, rx=None):
    data = list(data)
    wave = []
    for _ in range(cycles):
        if data and len(c.engines[e].tx) < 4:
            c.write_reg(R.eng(e, "TXFIFO"), data.pop(0))
        o = c.step(ui_in, 0)
        if wave_bit is not None:
            wave.append((o["uo_out"] >> wave_bit) & 1)
        if rx is not None:
            while c.engines[rx[0]].rx.q:
                rx[1].append(c.read_reg(R.eng(rx[0], "RXFIFO")))
    assert not data
    return wave


def decode_uart(wave, bit, strict=True):
    """Decode 8N1 from a per-cycle waveform; `bit` = cycles per bit (may be fractional)."""
    out, i = [], 0
    while i < len(wave) and wave[i] == 0:      # line is low until the program first runs
        i += 1
    while True:
        while i < len(wave) and wave[i] == 1:
            i += 1
        if i + 10 * bit > len(wave):
            return out
        s = i
        if strict:                              # every bit is exactly `bit` cycles long
            for k in range(9):
                seg = wave[s + k * bit: s + (k + 1) * bit]
                assert len(set(seg)) == 1, f"bit {k} of frame at {s} not stable: {seg}"
        assert wave[int(s + bit / 2)] == 0
        out.append(sum(wave[int(s + bit * (1.5 + k))] << k for k in range(8)))
        assert wave[int(s + bit * 9.5)] == 1, "stop bit"
        i = int(s + bit * 9.5)


def test_uart_tx_waveform_decodes_at_baud():
    msg = b"Hi!\x00\xff\x55\xa3"
    c = uart_tx_chip(3)                         # 4 ticks/bit * 3 cycles/tick = 12 cycles/bit
    wave = run_feeding(c, msg, 1200, wave_bit=2)
    assert bytes(decode_uart(wave, 12)) == msg


def test_uart_tx_fractional_divider():
    msg = b"\x0f\xf0\x81"
    c = uart_tx_chip(2, 128)                    # 2.5 cycles/tick -> 10 cycles/bit on average
    wave = run_feeding(c, msg, 600, wave_bit=2)
    assert bytes(decode_uart(wave, 10, strict=False)) == msg


def test_uart_tx_idle_high_and_start_bit_length():
    c = uart_tx_chip(1)
    wave = run_feeding(c, [], 20, wave_bit=2)
    assert wave[:2] == [0, 0] and set(wave[2:]) == {1}  # pull side 1 in cycle 0 -> pad cycle 2
    wave = run_feeding(c, [0x00], 60, wave_bit=2)
    # data visible in cycle 20: pull retires in 20, start bit (side 0) in 21 -> pad 23
    assert wave[:3] == [1, 1, 1] and wave[3:39] == [0] * 36 and wave[39:43] == [1] * 4


def test_uart_tx_to_uart_rx_loopback():
    # engine 0 TX on G14 (uo_out[3]); CTRL.loopback feeds uo_out[3] into G8 = uart_rx's pin
    msg = b"PEX\x00\xffok"
    c = uart_tx_chip(4, pin=14)                 # 16 cycles per bit
    install(c, 1, firmware("uart_rx"), CLKDIV_INT=2)   # 8 ticks per bit, 16 cycles
    c.write_reg(R.GLOBAL["CTRL"], 0x3 | 1 << 8)
    got = []
    run_feeding(c, msg, 16 * 11 * len(msg) + 400, rx=(1, got))
    assert bytes((w >> 8) & 0xFF for w in got) == msg
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0


def test_uart_rx_framing_error_raises_irq0():
    c = Chip()
    install(c, 0, firmware("uart_rx"), CLKDIV_INT=1)    # 8 cycles per bit
    frame = [1] * 20 + [0] + [1, 0, 1, 0, 1, 0, 1, 0] + [0] * 3 + [1] * 20
    for b in frame:
        for _ in range(8):
            c.step(b << 3, 0)                   # RX = G8 = ui_in[3]
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1
    assert (c.read_reg(R.eng(0, "RXFIFO")) >> 8) == 0x55


def test_spi_ctrl_loopback():
    # SCK = G13, MOSI = G14 (uo_out[3]), MISO = G8 <- uo_out[3] via CTRL.loopback
    prog = firmware("spi_ctrl_m0")
    assert prog.period == 4
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=2,
            PINCTRL0=R.pinctrl0(in_base=8, out_base=14, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=13))
    owner(c, 13, 2)
    owner(c, 14, 2)
    c.write_reg(R.GLOBAL["CTRL"], 0x1 | 1 << 8)
    sent = [0xA5, 0x3C, 0xFF, 0x01]
    got = []
    sck = run_feeding(c, [b << 8 for b in sent], 400, wave_bit=2, rx=(0, got))
    assert [w & 0xFF for w in got] == sent
    rises = [i for i in range(1, len(sck)) if sck[i] and not sck[i - 1]]
    assert len(rises) == 32
    assert {b - a for a, b in zip(rises, rises[1:])} == {8}  # 4 ticks x 2 cycles, no gaps


# ---------------------------------------------------------------- I2C with a target model
class I2CTarget:
    """Bus-level I2C target: ACKs its address and every following byte; optional stretch."""

    def __init__(self, addr, ack=True, stretch_after_bits=None, stretch=0):
        self.addr, self.ack = addr, ack
        self.sda_drive = self.scl_drive = 1
        self.prev = (1, 1)
        self.bits, self.bytes, self.events = [], [], []
        self.active = self.acking = False
        self.nbits = 0
        self.stretch_after_bits, self.stretch, self.hold = stretch_after_bits, stretch, 0
        self.stretch_log = []

    def update(self, scl, sda, cycle):
        pscl, psda = self.prev
        self.prev = (scl, sda)
        if self.hold:
            self.hold -= 1
            if not self.hold:
                self.scl_drive = 1
        if pscl and scl and psda and not sda:
            self.events.append(("S", cycle))
            self.active, self.bits, self.acking = True, [], False
        elif pscl and scl and not psda and sda:
            self.events.append(("P", cycle))
            self.active = False
            self.sda_drive = 1
        elif not pscl and scl and self.active and not self.acking:
            self.bits.append(sda)
        elif pscl and not scl and self.active:
            if self.acking:
                self.sda_drive, self.acking = 1, False
            elif len(self.bits) == 8:
                byte = sum(b << (7 - i) for i, b in enumerate(self.bits))
                self.bytes.append(byte)
                self.bits = []
                ok = self.ack and (len(self.bytes) > 1 or byte >> 1 == self.addr)
                if ok:
                    self.sda_drive, self.acking = 0, True
                else:
                    self.active = False
            self.nbits += 1
            if self.nbits == self.stretch_after_bits:
                self.scl_drive, self.hold = 0, self.stretch
                self.stretch_log.append(cycle)


def run_i2c(target, words, cycles=3000):
    c = Chip()
    install(c, 0, firmware("i2c_write"))
    c.write_reg(R.GLOBAL["PIN_OD"], 0b11)
    owner(c, 0, 2)
    owner(c, 1, 2)
    for w in words:
        c.write_reg(R.eng(0, "TXFIFO"), w)
    scl_wave = []
    for cyc in range(cycles):
        p = c.pins
        drv = [(p.uio_out >> i) & 1 if (p.uio_oe >> i) & 1 else 1 for i in (0, 1)]
        sda = drv[0] & target.sda_drive
        scl = drv[1] & target.scl_drive
        target.update(scl, sda, cyc)
        sda = drv[0] & target.sda_drive        # target may have changed its drive
        scl = drv[1] & target.scl_drive
        scl_wave.append(scl)
        c.step(0, sda | scl << 1)
    return c, scl_wave


def test_i2c_write_two_bytes_acked():
    t = I2CTarget(0x50)
    c, _ = run_i2c(t, [0xA0 << 8, 0x5A << 8])
    assert t.bytes == [0xA0, 0x5A]
    assert [e for e, _ in t.events] == ["S", "P"]
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0
    assert c.engines[0].pc == 1 and not c.engines[0].halted    # back at "pull block"


def test_i2c_nack_raises_irq_and_stops():
    t = I2CTarget(0x51)                          # wrong address: no ACK
    c, _ = run_i2c(t, [0xA0 << 8, 0x5A << 8])
    assert t.bytes == [0xA0]
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) & 1
    assert [e for e, _ in t.events] == ["S", "P"]


def test_i2c_clock_stretching():
    t = I2CTarget(0x50, stretch_after_bits=11, stretch=200)
    c, scl = run_i2c(t, [0xA0 << 8, 0x5A << 8], cycles=4000)
    assert t.bytes == [0xA0, 0x5A] and [e for e, _ in t.events] == ["S", "P"]
    s = t.stretch_log[0]
    assert scl[s + 1: s + 199] == [0] * 198      # held low by the target, not by the chip
    lows = [n for n in _run_lengths(scl) if n[0] == 0]
    assert max(n[1] for n in lows) >= 200


def _run_lengths(wave):
    out, cur, n = [], wave[0], 0
    for v in wave:
        if v == cur:
            n += 1
        else:
            out.append((cur, n))
            cur, n = v, 1
    out.append((cur, n))
    return out


# ---------------------------------------------------------------- SPI peripheral, external controller
MOSI, SCK, CS, MISO = 8, 9, 10, 13          # as in firmware/spi_periph_m0.pex


class SpiController:
    """Mode 0 controller driving the chip's pads cycle by cycle: MOSI changes while SCK is
    low, MISO is sampled in the cycle SCK rises (pad values), as a real controller would."""

    def __init__(self, chip, half, lead=None, e=0):
        self.c, self.half, self.lead, self.e = chip, half, half if lead is None else lead, e
        self.rx = []                              # RXFIFO words, in order

    def _step(self, sck, cs, mosi):
        ui = 1 << 1 | mosi << (MOSI - 5) | sck << (SCK - 5) | cs << (CS - 5)   # host CS_N idle
        o = self.c.step(ui, 0)
        while self.c.engines[self.e].rx.q:
            self.rx.append(self.c.read_reg(R.eng(self.e, "RXFIFO")))
        return o["uo_out"] >> (MISO - 11) & 1

    def idle(self, n):
        for _ in range(n):
            self._step(0, 1, 0)

    def frame(self, data, cut_after_bits=None):
        got = []
        for _ in range(self.lead):
            self._step(0, 0, 0)
        bits = 0
        for b in data:
            v = 0
            for i in range(7, -1, -1):
                m = b >> i & 1
                for _ in range(self.half):
                    self._step(0, 0, m)
                v = v << 1 | self._step(1, 0, m)
                for _ in range(self.half - 1):
                    self._step(1, 0, m)
                bits += 1
                if bits == cut_after_bits:
                    return got
            got.append(v)
        for _ in range(self.half):
            self._step(0, 0, 0)
        return got


def spi_periph_chip(replies=()):
    prog = firmware("spi_periph_m0")
    c = Chip()
    install(c, 0, prog)
    owner(c, MISO, 2)
    for r in replies:
        c.write_reg(R.eng(0, "TXFIFO"), r << 8)
    return c


@pytest.mark.parametrize("half", [8, 13, 40])
def test_spi_periph_both_directions(half):
    # f_sck = fclk / (2 * half); half = 8 is the limit (fclk / 16)
    c = spi_periph_chip([0xA5, 0x3C, 0x0F, 0xF0])
    m = SpiController(c, half)
    m.idle(20)
    got = m.frame([0x12, 0x80, 0x01, 0xFE])
    assert got == [0xA5, 0x3C, 0x0F, 0xF0]
    assert [w & 0xFF for w in m.rx] == [0x12, 0x80, 0x01, 0xFE]


def test_spi_periph_frames_and_late_replies():
    # replies queued between frames are picked up; an empty FIFO sends 0x00 and still receives
    c = spi_periph_chip([0x11])
    m = SpiController(c, 8)
    m.idle(10)
    assert m.frame([0xAA]) == [0x11]
    m.idle(10)
    c.write_reg(R.eng(0, "TXFIFO"), 0x22 << 8)
    m.idle(10)
    assert m.frame([0xBB, 0xCC]) == [0x22, 0x00]
    m.idle(10)
    assert [w & 0xFF for w in m.rx] == [0xAA, 0xBB, 0xCC]


def test_spi_periph_random_frames():
    # random frame lengths, CS_N gaps (down to 1 cycle), CS_N-to-SCK leads and speeds from
    # the limit (half = 8) up; each frame's replies are queued just before it
    import random
    rng = random.Random(5)
    for half in (8, 9, 12, 20):
        c = spi_periph_chip()
        m = SpiController(c, half, lead=rng.randrange(1, 20))
        m.idle(rng.randrange(1, 30))
        sent = []
        for _ in range(8):
            data = [rng.randrange(256) for _ in range(rng.randrange(1, 4))]
            replies = [rng.randrange(256) for _ in data]
            for r in replies:                      # the FIFO holds 4: queue them as we go
                c.write_reg(R.eng(0, "TXFIFO"), r << 8)
            assert m.frame(data) == replies
            sent += data
            m.idle(rng.randrange(1, 30))
        assert [w & 0xFF for w in m.rx] == sent


def test_spi_periph_too_fast_fails():
    # half = 6 (fclk / 12) is beyond the limit: the checks above are not vacuous
    c = spi_periph_chip([0xA5, 0x3C])
    m = SpiController(c, 6)
    m.idle(10)
    got = m.frame([0x12, 0x34])
    m.idle(10)
    assert got != [0xA5, 0x3C] or [w & 0xFF for w in m.rx] != [0x12, 0x34]
