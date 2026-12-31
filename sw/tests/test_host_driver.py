"""sw/host/pex_host.py (the RP2350 host driver) against the golden model: a fake SPI link
decodes each frame as regs.yaml host_spi describes it and applies it to pexsim, advancing the
model 8 cycles per SPI bit (SCK = fclk/8, the fastest the chip allows)."""

import os
import sys

import pytest

from helpers import firmware
from pexsim import Chip
from pexsim import regs as R

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import pex_host  # noqa: E402


class FakeLink:
    def __init__(self, chip, observe=None):
        self.c, self.err = chip, False
        self.observe = observe

    def tick(self, nbytes):
        for _ in range(64 * nbytes):
            if self.observe is None:
                self.c.step(0, 0)
            else:
                pins = self.c.pins
                levels = (~pins.uio_oe | pins.uio_out) & 3
                self.observe(levels)
                self.c.step(0, levels)

    def xfer(self, out):
        c = self.c
        halted = c.read_reg(R.GLOBAL["STATUS"]) & 0xF
        miso = [0xA0 | self.err << 2 | bool(halted) << 1]
        err, cmd = False, out[0]
        words = [out[i] << 8 | out[i + 1] for i in range(2, len(out) - 1, 2)]
        if cmd == 0x00:
            a = out[1]
            miso += [0, 0]
            for i in range((len(out) - 3) // 2):
                v = c.read_reg(a + i)
                miso += [v >> 8, v & 0xFF]
        elif cmd == 0x40:
            for i, w in enumerate(words):
                c.write_reg(out[1] + i, w)
        elif cmd & 0xC8 == 0x80:
            err = not c.load(cmd >> 4 & 3, words, out[1])
        elif cmd & 0xC8 == 0xC0:
            e = cmd >> 4 & 3
            ws = [out[i] << 8 | out[i + 1] for i in range(1, len(out) - 1, 2)]
            for w in ws:
                err |= len(c.engines[e].tx) >= 4
                c.write_reg(R.eng(e, "TXFIFO"), w)
        elif cmd & 0xC8 == 0xC8:
            e = cmd >> 4 & 3
            miso.append(len(c.engines[e].rx.q))
            for _ in range((len(out) - 2) // 2):
                err |= not c.engines[e].rx.q
                v = c.read_reg(R.eng(e, "RXFIFO"))
                miso += [v >> 8, v & 0xFF]
        self.err = err
        self.tick(len(out))
        return bytes(miso + [0] * (len(out) - len(miso)))


def host():
    c = Chip()
    return c, pex_host.PexHost(FakeLink(c).xfer)


def test_id_and_register_names_match_the_spec():
    c, h = host()
    assert h.check_id() == c.read_reg(R.GLOBAL["VERSION"])
    for name, off in pex_host.ENG.items():
        assert R.eng(1, name) == h.ereg(1, name)
    for name in ("CTRL", "STATUS", "IRQ_FLAGS", "PIN_OWNER0", "GPIO_OUT_LO", "PIN_FILT0"):
        assert R.GLOBAL[name] == getattr(pex_host, name)


def test_uart_loopback_through_the_driver():
    # uart_tx on engine 0 (G14), uart_rx on engine 1 (G8), CTRL.loopback ties uo_out[3] to G8
    c, h = host()
    tx, rx = firmware("uart_tx"), firmware("uart_rx")
    h.install(1, rx.words, rx.config, CLKDIV_INT=2)
    h.install(0, tx.words, tx.config, pins=[14], CLKDIV_INT=4,
              PINCTRL0=R.pinctrl0(out_base=14, out_count=1), PINCTRL1=R.pinctrl1(ss_base=14))
    h.write(pex_host.CTRL, h.read(pex_host.CTRL) | 1 << 8)
    msg, got = b"PEX host", []
    for i in range(0, len(msg), 4):              # the RX FIFO holds 4: read as we go
        h.send(0, list(msg[i:i + 4]))
        got += h.receive(1, 4, timeout=200, now=lambda: c.read_reg(R.GLOBAL["TSTAMP"]) // 64)
    assert bytes(w >> 8 & 0xFF for w in got) == msg
    assert h.irq_flags() == 0


def test_load_refused_while_running():
    c, h = host()
    tx = firmware("uart_tx")
    h.install(0, tx.words, tx.config)
    with pytest.raises(pex_host.PexError):
        h.load(0, tx.words)


def test_bad_status_byte_raises():
    h = pex_host.PexHost(lambda out: bytes(len(out)))      # MISO stuck low
    with pytest.raises(pex_host.PexError):
        h.check_id()


def test_bitbang_xfer_mode0():
    # a loopback wire MOSI -> MISO: each bit read is the bit set before the rising edge
    st = {"mosi": 0, "sck": 0, "cs": 1, "edges": 0}

    def sck(v):
        st["edges"] += v and not st["sck"]
        st["sck"] = v
    x = pex_host.bitbang_xfer(sck, lambda v: st.__setitem__("mosi", v), lambda: st["mosi"],
                              lambda v: st.__setitem__("cs", v))
    assert x(b"\xa5\x3c") == b"\xa5\x3c" and st["edges"] == 16 and st["cs"] == 1


def test_clkdiv():
    assert pex_host.clkdiv(37e6, 3 * 38e3) == (324, 144)
    assert pex_host.clkdiv(40e6, 4 * 1e6) == (10, 0)


def test_board_demo_ws2812():
    # board_tt.demo_ws2812 as the board would run it (SDK modules stubbed), pad recorded
    import types
    import ws2812_ref
    for m in ("ttboard", "ttboard.demoboard", "ttboard.mode"):
        sys.modules.setdefault(m, types.ModuleType(m))
    sys.modules["ttboard.demoboard"].DemoBoard = None
    sys.modules["ttboard.mode"].RPMode = None
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware"))
    import board_tt

    c = Chip()
    pad = []
    link = FakeLink(c)

    def tick(nbytes):
        for _ in range(64 * nbytes):
            pad.append(c.step(0, 0)["uo_out"] >> 3 & 1)
    link.tick = tick
    h = pex_host.PexHost(link.xfer)
    h.fclk = 32e6
    leds = [(32, 0, 0), (0, 0xA5, 32)]
    board_tt.demo_ws2812(h, leds)
    tick(40)                                     # 80 us: the last bits, then the latch
    frames = ws2812_ref.decode(pad, 1e9 / h.fclk)
    assert [ws2812_ref.colours(f) for f in frames] == [leds]
    with pytest.raises(ValueError):
        board_tt.demo_ws2812(h, leds * 2)

@pytest.mark.parametrize("name", ["i2c_write", "i2c_target"])
@pytest.mark.parametrize("run", [True, False])
def test_open_drain_install_keeps_bus_idle(name, run):
    chip = Chip()
    levels = []
    host = pex_host.PexHost(FakeLink(chip, levels.append).xfer)
    prog = firmware(name)
    # Take longer than one SPI frame to retire the initialization instruction.
    host.install_open_drain(0, prog.words, prog.config, pins=(0, 1),
                            run=run, CLKDIV_INT=2048)
    assert levels and set(levels) == {3}
    assert chip.pins.uio_oe & 3 == 0
    assert host.read(pex_host.PIN_OWNER0) & 0x3F == (0x12 if run else 0)
    assert chip.engines[0].halted is not run


@pytest.mark.parametrize("method,args", [("send", (0, [1])), ("receive", (0, 1))])
def test_timeout_requires_clock_before_spi(method, args):
    host = pex_host.PexHost(lambda _: pytest.fail("unexpected SPI frame"))
    with pytest.raises(ValueError, match="clock"):
        getattr(host, method)(*args, timeout=5)


@pytest.mark.parametrize("method,args", [("send", (0, [1])), ("receive", (0, 1))])
def test_fifo_timeout_across_clock_wrap(method, args):
    chip, h = host()
    h.push(0, [0] * 4)
    ticks = iter([14, 15, 0, 1])
    with pytest.raises(pex_host.PexError, match="timeout"):
        getattr(h, method)(*args, timeout=3, now=lambda: next(ticks),
                           ticks_diff=lambda end, start: (end - start + 8) % 16 - 8)
    assert next(ticks, None) is None
    assert h.tx_level(0) == 4


@pytest.mark.parametrize("method,args", [
    ("load", (-1, [1])), ("load", (2, [1])), ("push", (2, [])), ("pop", (-1, 1)),
    ("send", (2, [])), ("receive", (-1, 0)), ("eread", (2, "PC")),
    ("load", (0, [1], -1)), ("load", (0, [1], 64)), ("load", (0, [])),
    ("load", (0, [1] * 65)), ("load", (0, [1, 2], 63)),
    ("load", (0, [-1])), ("load", (0, [65536])),
    ("ewrite", (0, "CLKDIV_INT", -1)), ("ewrite", (0, "CLKDIV_INT", 65536)),
    ("ewrite", (1, "CLKDIV_FRAC", -1)), ("ewrite", (1, "CLKDIV_FRAC", 256)),
    ("write", (pex_host.ENGINE_BASE, 1, 256)),
    ("install", (0, [1], {"CLKDIV_FRAC": 256})),
    ("install_open_drain", (0, [1], {"CLKDIV_INT": -1}, (0, 1))),
])
def test_invalid_arguments_rejected_before_spi(method, args):
    h = pex_host.PexHost(lambda _: pytest.fail("unexpected SPI frame"))
    with pytest.raises(ValueError):
        getattr(h, method)(*args)


def test_program_and_divider_register_boundaries():
    _, h = host()
    h.load(1, [0xFFFF] * 64)
    h.load(0, [0], start=63)
    h.ewrite(1, "CLKDIV_INT", 0xFFFF)
    h.ewrite(1, "CLKDIV_FRAC", 255)
    assert h.eread(1, "CLKDIV_INT") == 0xFFFF
    assert h.eread(1, "CLKDIV_FRAC") == 255
    h.ewrite(1, "CLKDIV_INT", 0)


@pytest.mark.parametrize("fclk,tick", [(0, 1), (1, 0), (1, -1), (1, 2),
                                       (65536, 1), (float("inf"), 1)])
def test_invalid_clock_rates(fclk, tick):
    with pytest.raises(ValueError):
        pex_host.clkdiv(fclk, tick)


def test_clock_rate_boundaries_and_fractional_carry():
    assert pex_host.clkdiv(37e6, 37e6) == (1, 0)
    assert pex_host.clkdiv(65535 + 255 / 256, 1) == (65535, 255)
    assert pex_host.clkdiv(1.999, 1) == (2, 0)


def test_owner_validation_precedes_spi():
    def unexpected(frame):
        pytest.fail("invalid ownership must fail before any SPI transfer")

    h = pex_host.PexHost(unexpected)
    for pin in (-1, 24, 40, True, 1.5):
        with pytest.raises(ValueError, match="pin"):
            h.set_owner(pin, 3)
        with pytest.raises(ValueError, match="pin"):
            h.install(0, [0], {}, pins=iter([1, pin]))
    for code in (-1, 4, 8, True, 1.5):
        with pytest.raises(ValueError, match="owner"):
            h.set_owner(0, code)
    _, h = host()
    h.set_owner(23, 3)
    assert h.read(pex_host.PIN_OWNER0 + 4) == 3 << 9


def test_m6_dump_never_prefetches_rx():
    frames = []

    def link(data):
        frames.append(data)
        return bytes([0xa2]) + bytes(len(data) - 1)

    host = pex_host.PexHost(link)
    for tx in (0x50, 0x70):
        for address, count in [(tx, 1), (tx - 1, 2), (tx - 2, 5), (255, 2), (0, 0)]:
            with pytest.raises(ValueError):
                host.read(address, count)
        assert not frames
        assert host.read(tx - 2, 2) == [0, 0]
        assert host.read(tx + 2) == 0
        frames.clear()


def test_bitbang_cs_setup_and_recovery():
    events = []
    xfer = pex_host.bitbang_xfer(lambda v: events.append(v), lambda v: None,
                                lambda: 0, lambda v: events.append("off" if v else "on"),
                                lambda: events.append("wait"))
    xfer(b"\x00")
    assert events[:5] == ["on", "wait", "wait", "wait", 1]
    assert events[-5:] == [0, "wait", "off", "wait", "wait"]
