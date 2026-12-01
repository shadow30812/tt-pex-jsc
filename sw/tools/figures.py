"""Waveform figures for the write-up, simulated on the golden model (pexsim) running the real
firmware. Writes SVG files to docs/figures/. No plotting library needed.

    cd sw && ../pex/bin/python tools/figures.py

Every figure is the pad waveform of a test in sw/tests, so it shows what those tests check.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), os.path.join(HERE, "..", "tests")]
OUT = os.path.join(HERE, "..", "..", "docs", "figures")

import nec_ref  # noqa: E402
import test_codec as U  # noqa: E402
import test_e2e as E  # noqa: E402
import test_nec as N  # noqa: E402
import test_dht22 as DH  # noqa: E402
import test_hd44780 as LCD  # noqa: E402
import test_sdi12 as SD  # noqa: E402
from hd44780_ref import word  # noqa: E402
import test_tm1637 as TM  # noqa: E402
import test_wiegand as WG  # noqa: E402
import test_ws2812 as WS  # noqa: E402
from helpers import firmware, go, install, owner, setup  # noqa: E402
from pexsim import Chip  # noqa: E402
from pexsim import regs as R  # noqa: E402


def svg(path, title, signals, t0=0, t1=None, unit="cycles", scale=1.0, notes=()):
    """signals: [(name, [0/1 per sample])]; draws samples t0..t1 as digital traces."""
    t1 = t1 or max(len(s) for _, s in signals)
    W, left, rowh, top = 960, 110, 46, 40
    H = top + rowh * len(signals) + 34
    k = (W - left - 20) / (t1 - t0)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" '
         f'height="{H}" font-family="monospace" font-size="13">',
         f'<rect width="{W}" height="{H}" fill="white"/>',
         f'<text x="10" y="22" font-size="15" font-weight="bold">{title}</text>']
    for r, (name, s) in enumerate(signals):
        y0 = top + r * rowh
        hi, lo = y0 + 8, y0 + 32
        o.append(f'<text x="10" y="{y0 + 25}">{name}</text>')
        pts, prev = [], None
        for t in range(t0, min(t1, len(s))):
            y = hi if s[t] else lo
            x = left + (t - t0) * k
            if y != prev:
                if prev is not None:
                    pts.append(f"{x:.1f},{prev}")
                pts.append(f"{x:.1f},{y}")
                prev = y
        pts.append(f"{left + (min(t1, len(s)) - t0) * k:.1f},{prev}")
        o.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#1f5fa8" '
                 f'stroke-width="1.6"/>')
    ya = top + rowh * len(signals) + 6
    o.append(f'<line x1="{left}" y1="{ya}" x2="{W - 20}" y2="{ya}" stroke="#888"/>')
    span = (t1 - t0) * scale                         # axis from 0 at t0, in `unit`
    step = min(m * 10 ** e for e in range(-3, 7) for m in (1, 2, 5) if m * 10 ** e * 7 >= span)
    for i in range(int(span / step) + 1):
        x = left + i * step / scale * k
        o.append(f'<line x1="{x:.1f}" y1="{ya}" x2="{x:.1f}" y2="{ya + 5}" stroke="#888"/>')
        o.append(f'<text x="{x:.1f}" y="{ya + 19}" text-anchor="middle" fill="#555">'
                 f'{i * step:g}</text>')
    o.append(f'<text x="10" y="{ya + 19}" fill="#555">{unit}</text>')
    for x, text in notes:
        xs = left + (x - t0) * k
        o.append(f'<text x="{xs:.1f}" y="{top - 6}" fill="#a33" text-anchor="middle">{text}</text>')
    o.append("</svg>")
    with open(os.path.join(OUT, path), "w") as f:
        f.write("\n".join(o))
    print("wrote", path)


def uart():
    c = E.uart_tx_chip(3)
    wave = E.run_feeding(c, b"", 20, wave_bit=2) + E.run_feeding(c, b"P", 200, wave_bit=2)
    s = wave.index(0, 20)                           # start bit
    svg("uart_tx.svg", "UART TX (uart_tx): byte 0x50, 8N1, 12 cycles a bit",
        [("G13 TX", wave)], s - 12, s + 12 * 11,
        notes=[(s + 6, "start"), (s + 12 * 5 + 6, "b4=1"), (s + 12 * 7 + 6, "b6=1"),
               (s + 12 * 9 + 6, "stop")])


def spi():
    # setup of test_e2e.test_spi_ctrl_loopback: SCK = G13, MOSI = G14, 4 ticks x 2 cycles a bit
    c = Chip()
    install(c, 0, firmware("spi_ctrl_m0"), CLKDIV_INT=2,
            PINCTRL0=R.pinctrl0(in_base=8, out_base=14, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=13))
    owner(c, 13, 2)
    owner(c, 14, 2)
    sck, mosi = [], []
    data = [0xA5 << 8]
    for _ in range(90):
        if data:
            c.write_reg(R.eng(0, "TXFIFO"), data.pop())
        o = c.step(0, 0)
        sck.append(o["uo_out"] >> 2 & 1)
        mosi.append(o["uo_out"] >> 3 & 1)
    svg("spi_ctrl.svg", "SPI controller, mode 0 (spi_ctrl_m0): byte 0xA5, MSB first", [("G13 SCK", sck), ("G14 MOSI", mosi)], 0, 80)


def i2c():
    # test_e2e.run_i2c, also recording SDA
    t = E.I2CTarget(0x50)
    c = Chip()
    install(c, 0, firmware("i2c_write"))
    c.write_reg(R.GLOBAL["PIN_OD"], 0b11)
    c.step(0, 0b11)                                # the first instruction releases both lines
    owner(c, 0, 2)
    owner(c, 1, 2)
    for w in [0xA0 << 8, 0x5A << 8 | 0x80]:
        c.write_reg(R.eng(0, "TXFIFO"), w)
    sda_w, scl_w = [], []
    for cyc in range(3000):
        p = c.pins
        drv = [(p.uio_out >> i) & 1 if (p.uio_oe >> i) & 1 else 1 for i in (0, 1)]
        t.update(drv[1] & t.scl_drive, drv[0] & t.sda_drive, cyc)
        sda, scl = drv[0] & t.sda_drive, drv[1] & t.scl_drive
        sda_w.append(sda)
        scl_w.append(scl)
        c.step(0, sda | scl << 1)
    assert t.bytes == [0xA0, 0x5A]
    end = max(i for i in range(len(sda_w)) if not (sda_w[i] and scl_w[i])) + 40
    svg("i2c_write.svg", "I2C write (i2c_write): START, 0xA0, ACK, 0x5A, ACK, STOP", [("G0 SDA", sda_w), ("G1 SCL", scl_w)], 3, end)


def usb():
    period = 26.6875
    pkt = bytes([U.SYNC, 0xC3, 0x00, 0xFF])
    c = U.codec_chip()
    setup(U.TX_PROG, chip=c, start=False, SHIFTCTRL=U.SHIFT_R)
    U.usb_codec(c, 0, period)
    owner(c, U.DP, 2)
    owner(c, U.DM, 2)
    go(c, 0)
    wave, _ = U.run(c, int(period * 45), feed=pkt)
    dp = [w[0] for w in wave]
    dm = [w[1] for w in wave]
    s = dp.index(0) - 10 if 0 in dp else 0
    svg("usb_ls_tx.svg", "USB low speed TX via the line codec (40 MHz): SYNC, 0xC3, 0x00, 0xFF, EOP", [("D+", dp), ("D-", dm)], s, len(dp),
        unit="us", scale=1 / 40)


def nec():
    c = N.tx_chip(period=0)
    pad, _ = N.run_tx(c, [(0x04, 0x08)], 160 * 64)
    env = nec_ref.demodulate(pad, 3)
    rx = [1 - v for v in env]
    first = pad.index(1)
    tick_ms = 1e3 / (3 * nec_ref.CARRIER_HZ)
    svg("nec_frame.svg", "NEC IR frame (nec_tx): addr 0x04, cmd 0x08; LED pad and IR receiver output", [("G14 LED", pad), ("receiver", rx)],
        first - 200, first + 140 * 64, unit="ms", scale=tick_ms)
    svg("nec_carrier.svg", "NEC carrier, zoomed: 38 kHz, 1/3 duty, from side-set", [("G14 LED", pad)], first - 10, first + 40,
        unit="us", scale=tick_ms * 1e3)


def ws2812():
    fclk = 40e6
    wave = WS.run(WS.chip(fclk), [[(0x80, 0xFF, 0x00)]], fclk, gap_us=10)
    s = wave.index(1)
    svg("ws2812.svg", "WS2812 (ws2812, 4 instructions): G=0xFF then R=0x80; 1 = long high, "
        "0 = short high", [("G14 DATA", wave)], s - 20, s + 50 * 16, unit="us", scale=1 / 40)


def wiegand():
    # one cycle per tick here; on the chip a tick is 10 us (CLKDIV_INT = fclk * 10e-6)
    bits = WG.h10301(0x7B, 0x3039)
    pads, _ = WG.run_tx([bits], 26 * 104 + 800)
    s = pads.index((1, 1))
    b8 = "".join(map(str, bits[:8]))
    svg("wiegand.svg", f"Wiegand (wiegand_tx): H10301 card, bits {b8[:4]} {b8[4:]}; "
        "DATA0 pulse = 0, DATA1 = 1",
        [("G17 DATA0", [p[0] for p in pads]), ("G18 DATA1", [p[1] for p in pads])],
        s, s + 8 * 104 + 20, unit="ms", scale=0.01)


def dht22():
    # one cycle per tick here; on the chip a tick is 1 us (CLKDIV_INT = fclk * 1e-6)
    import random
    from dht22_ref import Sensor, frame
    _, _, line = DH.read(DH.reader(), Sensor(frame(652, 351), random.Random(1).randint))
    s = line.index(0)
    svg("dht22.svg", "DHT22 (dht22): 1 ms start, 80/80 us answer, bits 0000 0010 1000; "
        "long high = 1", [("G2 DATA", line)],
        s - 50, s + 1000 + 600 + 16 * 120, unit="ms", scale=0.001)


def tm1637():
    # one cycle per tick here; on the chip a tick is 1 us (CLKDIV_INT = fclk * 1e-6)
    _, _, _, wave = TM.run(TM.driver(), [[0x40]])
    s = wave.index((1, 0)) - 10                         # just before START
    svg("tm1637.svg", "TM1637 (tm1637): START, 0x40 LSB first, ACK (ninth clock), STOP",
        [("G2 CLK", [w[0] for w in wave]), ("G3 DIO", [w[1] for w in wave])],
        s, s + 140, unit="us", scale=1)


def hd44780():
    # one tick = 1 us; the LCD latches each nibble on E falling
    _, wave = LCD.run([word(ord("P"), rs=1)], power_on=0)
    s = wave.index(next(w for w in wave if w[2])) - 4
    sig = [("G17 RS", [w[0] for w in wave]), ("G18 E", [w[2] for w in wave])]
    sig += [(f"G{13 + k} D{4 + k}", [(w[1] >> k) & 1 for w in wave]) for k in range(4)]
    svg("hd44780.svg", "HD44780 (hd44780): 'P' = 0x50 as two nibbles, RS high, then 40 us wait",
        sig, s, s + 60, unit="us", scale=1)


def sdi12():
    # 32 cycles per bit here; on the chip 1 bit = 833 us (CLKDIV = fclk / 9600)
    tr = []
    SD.run([("0!", True)], [SD.Sensor(SD.P, rnd=SD.random.Random(1))], trace=tr)
    line, drv = [t[0] for t in tr], [t[1] for t in tr]
    sig = [("G0 line", line), ("G0 oe", drv)]
    svg("sdi12.svg", "SDI-12 (sdi12): break, marking, \"0!\", release, sensor answers \"0\" CR LF",
        sig, 0, len(tr), unit="bits", scale=1 / SD.P)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (uart, spi, i2c, usb, nec, ws2812, wiegand, dht22, tm1637, hd44780, sdi12):
        f()
