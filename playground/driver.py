"""PEX playground: assemble a program with pexasm and run it on pexsim, in the browser (Pyodide)
or locally. Scenarios use the pin setups and bus models from the tests; one program's
text comes from the page, so an edit to the firmware shows up on the pins.

    cd playground && python driver.py uart_tx        # local check, prints a summary
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "py"), os.path.join(HERE, "..", "sw")):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

import pexasm  # noqa: E402
from bench.usb import (DEVICE_DESC, DM, DP, GET_DESCRIPTOR, PID, USB_CTRL, VERDICT,
                       UsbCable, bitp, data_packet, token, turnaround_ok, turnaround_source)
from pexsim import Chip  # noqa: E402
from pexsim import regs as R  # noqa: E402

CLK_NS = 20                      # 50 MHz release clock
WS2812_DIV = divmod(round(256 * 1e9 / (CLK_NS * 8_000_000)), 256)
USB_CLK_NS = 20.832              # 48 MHz USB simulation period
USB_TIMER_PRESETS = (231, 232)    # adjacent settings in the stock model run


def owner(c, pin, code):
    k, i = divmod(pin, 5)
    a = R.GLOBAL[f"PIN_OWNER{k}"]
    c.write_reg(a, (c.read_reg(a) & ~(7 << 3 * i)) | code << 3 * i)


def install(c, e, prog, **regs):
    c.load(e, prog.words)
    for name, v in {**prog.config, **regs}.items():
        c.write_reg(R.eng(e, name), v)
    c.write_reg(R.GLOBAL["CTRL"], c.read_reg(R.GLOBAL["CTRL"]) | 1 << e)
    c.write_reg(R.eng(e, "DBG"), c.read_reg(R.eng(e, "DBG")) & ~1)


def uo(o, pin):                 # G13..G18 = uo_out[2..7]
    return o["uo_out"] >> (pin - 11) & 1


def parse_bytes(text):
    """'Hello' or '0xA5 0x5A 17': quoted-free text is taken as hex/decimal numbers if every
    token parses, else as ASCII."""
    toks = text.replace(",", " ").split()
    try:
        return [int(t, 0) & 0xFF for t in toks]
    except ValueError:
        return list(text.encode("latin-1", "replace"))


# ------------------------------------------------------------------------- decoders
def decode_uart(wave, bit):
    out, i = [], 0
    while i < len(wave) and wave[i] == 0:
        i += 1
    while True:
        while i < len(wave) and wave[i] == 1:
            i += 1
        if i + 10 * bit > len(wave):
            return out
        b = sum(wave[int(i + (k + 1.5) * bit)] << k for k in range(8))
        out.append(b)
        i = int(i + 9.5 * bit)


def decode_spi(sck, mosi, mode=0):
    sample_level = 1 ^ (mode >> 1) ^ (mode & 1)
    bits, out = [], []
    for t in range(1, len(sck)):
        if sck[t] != sck[t - 1] and sck[t] == sample_level:
            bits.append(mosi[t])
            if len(bits) == 8:
                out.append(sum(b << (7 - k) for k, b in enumerate(bits)))
                bits = []
    return out


class I2CTarget:
    """Bus-level I2C target that ACKs its address and every following byte."""

    def __init__(self, addr):
        self.addr, self.sda_drive, self.prev = addr, 1, (1, 1)
        self.bits, self.bytes, self.events = [], [], []
        self.active = self.acking = False

    def update(self, scl, sda):
        pscl, psda = self.prev
        self.prev = (scl, sda)
        if pscl and scl and psda and not sda:
            self.events.append("S")
            self.active, self.bits, self.acking = True, [], False
        elif pscl and scl and not psda and sda:
            self.events.append("P")
            self.active, self.sda_drive = False, 1
        elif not pscl and scl and self.active and not self.acking:
            self.bits.append(sda)
        elif pscl and not scl and self.active:
            if self.acking:
                self.sda_drive, self.acking = 1, False
            elif len(self.bits) == 8:
                byte = sum(b << (7 - k) for k, b in enumerate(self.bits))
                self.bytes.append(byte)
                self.bits = []
                if len(self.bytes) > 1 or byte >> 1 == self.addr:
                    self.sda_drive, self.acking = 0, True
                else:
                    self.events.append("NACK")
                    self.active = False


def decode_ws2812(wave):
    """High pulse longer than 625 ns = 1. Returns the bits."""
    bits, t = [], 0
    while t < len(wave):
        if wave[t]:
            s = t
            while t < len(wave) and wave[t]:
                t += 1
            bits.append(1 if (t - s) * CLK_NS > 625 else 0)
        t += 1
    return bits


# ------------------------------------------------------------------------- scenarios
def run_uart_edges(prog, data, cycles):
    return run_uart_tx(prog, data, cycles, explain=True)


def run_uart_tx(prog, data, cycles, explain=False):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=3, PINCTRL0=R.pinctrl0(out_base=13, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=13))
    owner(c, 13, 2)
    q, tx, writes, edges = list(data), [], {}, []
    e = c.engines[0]
    for t in range(cycles):
        if q and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), q.pop(0))
        pc, before = e.pc, e.pin_out & (1 << 13)
        level = uo(c.step(0, 0), 13)
        if explain:
            if before != e.pin_out & (1 << 13):
                retired = c.retired[-1] if c.retired else None
                writes[t + 2] = dict(pc=pc, tick=t, retired=bool(
                    retired and retired["cycle"] == t and retired["pc"] == pc))
            change = writes.pop(t, None)
            if tx and tx[-1] != level:
                edge = dict(cycle=t, level=level, origin="pin setup")
                if change:
                    edge.update(change, origin="engine", engine=0)
                edges.append(edge)
        tx.append(level)
    got = decode_uart(tx, 12)
    msg = f"UART decoder (12 cycles a bit): {fmt(got)}"
    traces = {"G13 TX": tx}
    if not explain:
        return c, traces, msg, got == list(data)
    falls = next((i for i, edge in enumerate(edges) if not edge["level"]), None)
    if falls is not None and falls + 1 < len(edges):
        width = edges[falls + 1]["cycle"] - edges[falls]["cycle"]
        msg += f"\nFirst low pulse: {width} cycles ({width * CLK_NS} ns)"
    return c, traces, msg, got == list(data), [], {"G13 TX": edges}


def run_uart_rx(prog, data, cycles):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=2)                     # 8 ticks a bit, 16 cycles
    line = [1] * 40
    for b in data:
        line += [0] + [b >> k & 1 for k in range(8)] + [1, 1]
    rx, words = [], []
    for t in range(cycles):
        v = line[t // 16 + 0] if t // 16 < len(line) else 1
        rx.append(v)
        c.step(v << 3, 0)                                 # G8 = ui_in[3]
        while c.engines[0].rx.q:
            words.append(c.read_reg(R.eng(0, "RXFIFO")))
    got = [w >> 8 & 0xFF for w in words]
    irq = c.read_reg(R.GLOBAL["IRQ_FLAGS"])
    return c, {"G8 RX": rx}, (f"RX FIFO bytes (word >> 8): {fmt(got)}"
                              + ("   IRQ 0 (framing error)" if irq & 1 else "")), got == list(data)


def run_spi(prog, data, cycles):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=2, PINCTRL0=R.pinctrl0(in_base=8, out_base=14, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=13))
    owner(c, 13, 2)
    owner(c, 14, 2)
    c.write_reg(R.GLOBAL["CTRL"], c.read_reg(R.GLOBAL["CTRL"]) | 1 << 8)    # MOSI -> MISO
    q, sck, mosi, words = [b << 8 for b in data], [], [], []
    for _ in range(cycles):
        if q and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), q.pop(0))
        o = c.step(0, 0)
        sck.append(uo(o, 13))
        mosi.append(uo(o, 14))
        while c.engines[0].rx.q:
            words.append(c.read_reg(R.eng(0, "RXFIFO")))
    got = decode_spi(sck, mosi)
    back = [w & 0xFF for w in words]
    return c, {"G13 SCK": sck, "G14 MOSI": mosi}, (
        f"MOSI decoder: {fmt(got)}   RX FIFO (MISO = MOSI by CTRL.loopback): {fmt(back)}"), \
        got == list(data)


def run_bridge(prog, data, cycles, mode):
    """UART words go straight into the other engine's TX FIFO."""
    if not data:
        raise ValueError("the bridge needs at least one UART byte")
    c = Chip()
    uart = pexasm.assemble(firmware_text("uart_rx"))
    baud = 250_000
    bit_cycles = 1e9 / (CLK_NS * baud)
    div, frac = divmod(round(256 * bit_cycles / 8), 256)
    install(c, 0, uart, CLKDIV_INT=div, CLKDIV_FRAC=frac,
            SHIFTCTRL=uart.config["SHIFTCTRL"] | 1 << 14)   # chain_out
    install(c, 1, prog, CLKDIV_INT=5,
            SHIFTCTRL=prog.config.get("SHIFTCTRL", 0) & ~(1 << 8),   # MISO RX FIFO is unused
            PINCTRL0=R.pinctrl0(in_base=9, out_base=15, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=14))
    for _ in range(20):
        c.step(1 << 3, 0)                                 # UART idle; let SCK settle before claiming pins
    owner(c, 14, 3)
    owner(c, 15, 3)
    owner(c, 16, 1)                                       # host GPIO, CS stays low for the burst
    line = [1] + [v for b in data for v in ([0] + [b >> k & 1 for k in range(8)] + [1])]
    rx, sck, mosi, cs = [], [], [], []
    for t in range(cycles):
        bit = int(t / bit_cycles)
        level = line[bit] if bit < len(line) else 1
        o = c.step(level << 3, 0)                         # no host register or FIFO accesses
        rx.append(level)
        sck.append(uo(o, 14))
        mosi.append(uo(o, 15))
        cs.append(uo(o, 16))
    # The first sample predates the pin-owner update; it is not an SCK edge.
    got = decode_spi(sck[1:], mosi[1:], mode)
    idle = mode >> 1
    good = (got == list(data) and sck[1] == sck[-1] == idle and not any(cs[1:])
            and not any(e.trapped for e in c.engines) and not c.irq_flags & 1)
    marks = [{"cycle": math.ceil(bit_cycles), "label": "UART start"}]
    first = next((t for t in range(2, cycles) if sck[t] != sck[t - 1]), None)
    if first is not None:
        marks.append({"cycle": first, "label": "SPI starts"})
    text = (f"SPI mode {mode} decoder: {fmt(got)}\n"
            f"SCK idle: {sck[-1]} (expected {idle}); no host register access during the transfer")
    return c, {"G8 UART": rx, "G14 SCK": sck, "G15 MOSI": mosi, "G16 CS_N": cs}, text, good, marks


def run_usb_deadline(prog, data, cycles):
    """A low-speed control read, with measured reply windows on the wire."""
    if not 1 <= len(data) <= 8:
        raise ValueError("queue 1 to 8 reply bytes for USB low speed")
    period = 1e9 / (USB_CLK_NS * 1_500_000)
    dev_period = bitp(period) / 16
    c = Chip(has_crc=[True, False], has_codec=[False, True])
    install(c, 0, pexasm.assemble(firmware_text("usb_crc")), CLKDIV_INT=1)
    install(c, 1, prog, CLKDIV_INT=1, CDC_CTRL=USB_CTRL, CDC_BITP=bitp(period),
            CDC_PINS=DP, CDC_SYNC=0x8000, CDC_SMASK=0xFF00)
    owner(c, DP, 3)
    owner(c, DM, 3)
    owner(c, VERDICT, 2)
    b = UsbCable(c, dev_period, period, limit=cycles)
    lines, marks, windows, sent, replies = [], [], [], [], []
    good = True

    def exchange(name, pkt, expected=None):
        nonlocal good
        sent.append(pkt)
        end = b.send(pkt)
        reply, ta = b.reply(end)
        if expected is None:
            good &= reply is None
            return
        deadline = end + int(5000 // USB_CLK_NS)          # last sampled cycle within 7.5 bit times
        marks.extend([{"cycle": end, "label": f"{name} EOP"},
                      {"cycle": deadline, "label": "last on-time sample"}])
        windows.append((end, deadline))
        if ta is None:
            lines.append(f"{name}: no reply in the capture")
        else:
            delay = round(ta * period)
            margin = round(5000 - delay * USB_CLK_NS, 3)
            late = margin < 0
            replies.append(dict(name=name, end=end, cycle=end + delay, ns=delay * USB_CLK_NS,
                                margin=margin, correct=reply == expected, on_time=turnaround_ok(ta)))
            marks.append({"cycle": end + delay, "label": "late reply" if late else "reply",
                          "late": late})
            lines.append(f"{name}: {fmt(reply)}   {ta:.3f} bit times ({delay * USB_CLK_NS:.3f} ns), "
                         f"deadline margin {margin:+.3f} ns")
        good &= reply == expected and ta is not None and turnaround_ok(ta)

    b.idle(20)
    exchange("SETUP token", token("SETUP"))
    exchange("SETUP data -> ACK", data_packet("DATA0", GET_DESCRIPTOR), bytes([PID["ACK"]]))
    exchange("empty IN -> NAK", token("IN"), bytes([PID["NAK"]]))
    answer = data_packet("DATA1", data)
    b.load_reply(answer)
    b.idle(10)
    exchange("queued IN -> DATA1", token("IN"), answer)
    exchange("host ACK", bytes([PID["ACK"]]))
    exchange("OUT token", token("OUT"))
    exchange("status -> ACK", data_packet("DATA1", []), bytes([PID["ACK"]]))
    good &= b.host_rx_packets() == [(pkt[0], pkt[1:]) for pkt in sent]
    window = [0] * b.t
    for start, end in windows:
        window[start:end + 1] = [1] * (end + 1 - start)
    traces = {"G0 D+": [dp for dp, dm in b.bus], "G1 D-": [dm for dp, dm in b.bus],
              "7.5-bit window": window}
    edges = {name: [dict(cycle=t, level=v, origin=b.drivers[t])
                    for t, v in runlength(traces[name])[1:]]
             for name in ("G0 D+", "G1 D-")}
    if replies:
        lines.append(f"Smallest observed margin to the 5000 ns deadline: {min(r['margin'] for r in replies):+.3f} ns")
    lines.append("Allowed turnaround: 2 to 7.5 bit times; FIFO service uses model registers.")
    return c, traces, "\n".join(lines), good, marks, edges, replies


def run_i2c(prog, data, cycles):
    t = I2CTarget(data[0] >> 1 if data else 0x50)
    c = Chip()
    install(c, 0, prog)
    c.write_reg(R.GLOBAL["PIN_OD"], 0b11)
    c.step(0, 0b11)
    owner(c, 0, 2)
    owner(c, 1, 2)
    for k, b in enumerate(data):                          # bit 7 = last byte of the transfer
        c.write_reg(R.eng(0, "TXFIFO"), b << 8 | (0x80 if k == len(data) - 1 else 0))
    sda_w, scl_w = [], []
    for _ in range(cycles):
        p = c.pins
        drv = [(p.uio_out >> i) & 1 if (p.uio_oe >> i) & 1 else 1 for i in (0, 1)]
        t.update(drv[1], drv[0] & t.sda_drive)
        sda, scl = drv[0] & t.sda_drive, drv[1]
        sda_w.append(sda)
        scl_w.append(scl)
        c.step(0, sda | scl << 1)
    return c, {"G0 SDA": sda_w, "G1 SCL": scl_w}, (
        f"I2C target got: {fmt(t.bytes)}   bus events: {' '.join(t.events)}"), t.bytes == list(data)


def run_ws2812(prog, data, cycles):
    c = Chip()
    div, frac = WS2812_DIV
    install(c, 0, prog, CLKDIV_INT=div, CLKDIV_FRAC=frac,
            PINCTRL1=R.pinctrl1(ss_base=14))       # 8 MHz ticks
    owner(c, 14, 2)
    data = data + [0] * (-len(data) % 3)
    bits = "".join(f"{b:08b}" for b in data)
    q = [int(bits[i:i + 12].ljust(12, "0"), 2) << 4 for i in range(0, len(bits), 12)]
    wave = []
    for _ in range(cycles):
        if q and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), q.pop(0))
        wave.append(uo(c.step(0, 0), 14))
    got = decode_ws2812(wave)
    gb = [sum(b << (7 - k) for k, b in enumerate(got[i:i + 8])) for i in range(0, len(got) - 7, 8)]
    leds = [f"G{gb[i]:02X} R{gb[i+1]:02X} B{gb[i+2]:02X}" for i in range(0, len(gb) - 2, 3)]
    return c, {"G14 DATA": wave}, "LED colours: " + (", ".join(leds) or "(none)"), \
        gb[:len(data)] == data


def run_la(prog, data, cycles):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=1, PINCTRL0=R.pinctrl0(in_base=8))
    lv, sent, words, waves = 0b111, [], [], {f"G{8 + i}": [] for i in range(3)}
    for t in range(cycles):
        k = (t - 40) // 60
        if t >= 40 and (t - 40) % 60 == 0 and k < len(data):
            lv = data[k] & 7
            sent.append(lv)
        for i in range(3):
            waves[f"G{8 + i}"].append(lv >> i & 1)
        c.step(lv << 3 | 0b11000000, 0)               # G11, G12 held high
        while c.engines[0].rx.q:
            words.append(c.read_reg(R.eng(0, "RXFIFO")))
    rec = [(words[i], words[i + 1]) for i in range(0, len(words) - 1, 2)]
    t0 = rec[0][0] if rec else 0
    text = "records (cycles after the first, G10..G8): " + ", ".join(
        f"+{(s - t0) & 0xFFFF}:{v & 7:03b}" for s, v in rec)
    got = [v & 7 for _, v in rec[1:]]
    want = [v for i, v in enumerate(sent) if v != ([0b111] + sent)[i]]   # only real changes
    return c, waves, text, got == want


def run_ps2(prog, data, cycles):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=1)
    clk, dat = [1] * 40, [1] * 40                         # keyboard: 24 cycles a bit, 12 low
    for b in data:
        for v in ps2_bits(b):
            clk += [1] * 12 + [0] * 12
            dat += [dat[-1]] * 6 + [v] * 18               # DATA changes mid-high, before the fall
        clk += [1] * 30
        dat += [1] * 30
    words = []
    for t in range(cycles):
        k, d = (clk[t], dat[t]) if t < len(clk) else (1, 1)
        c.step(k << 3 | d << 4, 0)                        # CLK G8 = ui_in[3], DATA G9 = ui_in[4]
        while c.engines[0].rx.q:
            words.append(c.read_reg(R.eng(0, "RXFIFO")))
    decoded = [ps2_word(w) for w in words]
    got = [byte for byte, _ in decoded]
    bad = sum(not good for _, good in decoded)
    n = min(cycles, len(clk))
    return c, {"G8 CLK": clk[:n], "G9 DATA": dat[:n]}, (
        f"RX FIFO bytes ((word >> 6) & 0xFF): {fmt(got)}"
        + (f"   {bad} frame(s) with bad start/parity/stop" if bad else "")), got == list(data) and not bad


def ps2_bits(b):
    return [0] + [b >> k & 1 for k in range(8)] + [1 - bin(b).count("1") % 2, 1]


def ps2_word(w):
    bits = [w >> (5 + i) & 1 for i in range(11)]
    return w >> 6 & 0xFF, bits[0] == 0 and bits[10] == 1 and sum(bits[1:10]) % 2 == 1


def run_ps2_fault(prog, data, cycles):
    if len(data) != 1:
        raise ValueError("supply one byte for the complete PS/2 frame")
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=1)
    install(c, 1, pexasm.assemble(firmware_text("ps2_rx")), CLKDIV_INT=1)
    half = round(40_000 / CLK_NS)
    gap = round(1_250_000 / CLK_NS)
    clk, dat = [1] * half, [1] * half

    def append_bits(bits):
        for value in bits:
            clk.extend([1] * half + [0] * half)
            dat.extend([dat[-1]] * (half // 2) + [value] * (2 * half - half // 2))

    append_bits(ps2_bits(0x5A)[:4])
    cut = len(clk)
    clk.extend([1] * gap)
    dat.extend([1] * gap)
    restart = len(clk) + half
    append_bits(ps2_bits(data[0]))
    clk.extend([1] * half)
    dat.extend([1] * half)
    if cycles < len(clk):
        raise ValueError(f"PS/2 capture needs at least {len(clk)} cycles")

    irq, words = [], [[], []]
    marks = [dict(cycle=cut, label="clock stops after four bits"),
             dict(cycle=restart, label="next frame: first falling edge")]
    for t, (k, d) in enumerate(zip(clk, dat)):
        c.step(k << 3 | d << 4, 0)
        irq.append(c.irq_flags & 1)
        if t and irq[t] and not irq[t - 1]:
            marks.append(dict(cycle=t, label="IRQ 0: receiver drops partial frame"))
        for e, received in enumerate(words):
            if c.engines[e].rx.q:
                received.append(ps2_word(c.read_reg(R.eng(e, "RXFIFO"))))
                label = "receiver with timeout" if e == 0 else "receiver without timeout"
                byte, good = received[-1]
                marks.append(dict(cycle=t, label=f"{label}: {byte:02X} ({'valid' if good else 'invalid'})"))

    lines = []
    for label, received in zip(("With timeout", "Without timeout"), words):
        result = ", ".join(f"{byte:02X} ({'valid' if good else 'invalid'})" for byte, good in received)
        lines.append(f"{label}: {result or '(none)'}")
    traces = {"G8 CLK": clk, "G9 DATA": dat, "IRQ 0": irq}
    edges = {name: [dict(cycle=t, level=v, origin="PS/2 keyboard") for t, v in runlength(traces[name])[1:]]
             for name in ("G8 CLK", "G9 DATA")}
    drops = [t for t, v in runlength(irq)[1:] if v]
    good = (len(drops) == 1 and cut < drops[0] < restart and words[0] == [(data[0], True)]
            and len(words[1]) == 1 and c.engines[1].isr_cnt == 4)
    return c, traces, "\n".join(lines), good, sorted(marks, key=lambda m: m["cycle"]), edges


SCENARIOS = {
    "uart_tx": dict(title="UART transmitter", firmware="uart_tx", run=run_uart_tx,
                    data="Hi PEX", cycles=1000,
                    note="Engine 0 on G13, CLKDIV 3: 4 ticks a bit = 12 cycles. Each data byte is one TX FIFO word."),
    "uart_rx": dict(title="UART receiver", firmware="uart_rx", run=run_uart_rx,
                    data="OK!", cycles=1300,
                    note="The page drives G8 with 8N1 frames at 16 cycles a bit; engine 0 samples at 8 ticks a bit and pushes each byte to its RX FIFO."),
    "spi_ctrl_m0": dict(title="SPI controller, mode 0", firmware="spi_ctrl_m0", run=run_spi,
                        data="0xA5 0x3C 0x81", cycles=320,
                        note="SCK G13 (side-set), MOSI G14; CTRL.loopback feeds MOSI back as MISO, so the RX FIFO returns what was sent."),
    "i2c_write": dict(title="I2C controller write", firmware="i2c_write", run=run_i2c,
                      data="0xA0 0x5A 0x01", cycles=4200,
                      note="Open drain on G0 SDA / G1 SCL against a bus-level target that ACKs address 0x50. The first byte is the address byte."),
    "ws2812": dict(title="WS2812 LEDs", firmware="ws2812", run=run_ws2812,
                   data="0xFF 0x00 0x80", cycles=1800,
                   note=f"One LED: G, R, B, MSB first, 8 MHz ticks (CLKDIV {WS2812_DIV[0]} + {WS2812_DIV[1]}/256). A 1 is a long high pulse."),
    "ps2_rx": dict(title="PS/2 keyboard receiver", firmware="ps2_rx", run=run_ps2,
                   data="0x4D 0xF0 0x4D", cycles=950,
                   note="The page plays a keyboard on G8 CLK / G9 DATA (24 cycles a bit; real keyboards are much slower, the program only waits for edges). 0x4D is 'p' pressed, 0xF0 0x4D released. Each RX word holds one 11-bit frame in [15:5]."),
    "logic_analyzer": dict(title="Logic analyzer", firmware="logic_analyzer", run=run_la,
                           data="6 4 5 1 3 7 2", cycles=520,
                           note="The page sets G8..G10 to each value below (bits 2..0 = G10..G8) every 60 cycles; the engine records (TSTAMP, levels) for every change. Watch the time stamps: exactly 60 cycles apart."),
}


SCENARIOS.update({
    f"uart_spi_m{mode}": dict(
        title=f"UART-to-SPI bridge, mode {mode}", firmware=f"spi_ctrl_m{mode}",
        run=lambda prog, data, cycles, mode=mode: run_bridge(prog, data, cycles, mode),
        data="PEX", cycles=7200, engine=1, test="test/test_pairs.py",
        note="Engine 0's UART RX feeds engine 1 with chain_out. Edit the SPI program "
             "or select another mode. CS stays low; the host is idle once the UART starts.")
    for mode in range(4)
})
SCENARIOS["usb_deadline"] = dict(
    title="USB low-speed reply deadline", clock_ns=USB_CLK_NS, firmware="usb_dev", run=run_usb_deadline,
    data=" ".join(f"0x{b:02X}" for b in DEVICE_DESC), cycles=23000, engine=1,
    test="test/test_usb_turnaround.py",
    note="Engine 0 checks the CRC; engine 1 replies. The host model tries IN before and after "
         "the CPU queues a reply. Change tmr_reload0 to move the reply. "
         "The bytes field supplies 1 to 8 DATA1 payload bytes.")

SCENARIOS["ps2_fault"] = dict(
    title="PS/2 recovery after a cut-off frame", firmware="ps2_rx_resync",
    run=run_ps2_fault, data="0x1C", cycles=140_000, test="sw/tests/test_ps2.py",
    note="Both engines see the same keyboard. It stops after four bits of 0x5A, "
         "then sends the byte below. Engine 0 has a timeout; engine 1 runs ps2_rx.")
SCENARIOS["uart_edges"] = dict(
    title="UART waveform to source", firmware="uart_tx", run=run_uart_edges,
    data="0x55", cycles=160,
    note="Click a TX edge or choose it below the trace. Change [3] to [2] on the start "
         "bit and run again. 0x55 makes the first data bit high, so the first low pulse is the start bit.")



def fmt(bs):
    return " ".join(f"{b:02X}" for b in bs) or "(none)"


def runlength(wave):
    out, prev = [], None
    for t, v in enumerate(wave):
        if v != prev:
            out.append([t, int(v)])
            prev = v
    return out


def firmware_text(name):
    for d in (os.path.join(HERE, "py", "firmware"), os.path.join(HERE, "..", "sw", "firmware")):
        p = os.path.join(d, name + ".pex")
        if os.path.exists(p):
            with open(p) as f:
                return f.read()
    raise FileNotFoundError(name)


def scenario_list():
    return json.dumps([{"id": k, "title": v["title"], "data": v["data"], "cycles": v["cycles"],
                        "note": v["note"], "firmware": v["firmware"], "test": v.get("test"),
                        "source": scenario_source(k)}
                       for k, v in SCENARIOS.items()])


def scenario_source(name):
    source = firmware_text(SCENARIOS[name]["firmware"])
    if name == "ps2_fault":
        # Show the actual 1 MHz timer setting in the editable source.
        source = source.replace("tmr_prescale=36", f"tmr_prescale={round(1000 / CLK_NS) - 1}")
    return turnaround_source(source) if name == "usb_deadline" else source


def usb_boundary_results():
    name = "usb_deadline"
    sc = SCENARIOS[name]
    return {ticks: json.loads(run(name, turnaround_source(firmware_text(sc["firmware"]), ticks),
                                  sc["data"], sc["cycles"])) for ticks in USB_TIMER_PRESETS}


def prerun():
    scenarios = json.loads(scenario_list())
    results = {s["id"]: json.loads(run(s["id"], s["source"], s["data"], s["cycles"]))
               for s in scenarios}
    for name, result in results.items():
        if not (result["ok"] and result["match"]):
            raise ValueError(f"{name}: {result.get('errors', result.get('decoded'))}")
    boundary = usb_boundary_results()
    for ticks, margin in zip(USB_TIMER_PRESETS, (0.320, -20.512)):
        result = boundary[ticks]
        if not (result["ok"] and result["match"] == (margin >= 0)
                and len(result["replies"]) == 4
                and all(r["correct"] and r["margin"] == margin for r in result["replies"])):
            raise ValueError(f"USB timer {ticks}: {result.get('errors', result.get('decoded'))}")
    return dict(scenarios=scenarios, results=results, usb_boundary=boundary)


def run(scenario, source, data_text, cycles):
    sc = SCENARIOS[scenario]
    cycles = max(50, min(int(cycles), 200_000))
    try:
        prog = pexasm.assemble(source)
    except pexasm.AsmError as e:
        return json.dumps({"ok": False, "errors": e.errors})
    except Exception as e:                                  # parser bugs should not kill the page
        return json.dumps({"ok": False, "errors": [f"{type(e).__name__}: {e}"]})
    listing = [{"addr": i, "word": f"{w:04X}", "src": prog.source[i] if i < len(prog.source) else ""}
               for i, w in enumerate(prog.words)]
    data = parse_bytes(data_text)
    try:
        c, traces, decoded, match, *extras = sc["run"](prog, data, cycles)
    except Exception as e:
        return json.dumps({"ok": False, "errors": [f"simulation: {type(e).__name__}: {e}"],
                           "listing": listing})
    engine = sc.get("engine", 0)
    e = c.engines[engine]
    edges = extras[1] if len(extras) > 1 else {}
    for trace in edges.values():
        for event in trace:
            pc = event.get("pc")
            if pc is not None and pc < len(prog.lines):
                event["line"], event["source"] = prog.lines[pc], prog.source[pc]
    return json.dumps({
        "ok": True, "listing": listing, "warnings": prog.warnings,
        "timing": prog.timing_report, "config": {k: f"0x{v:04X}" for k, v in prog.config.items()},
        "cycles": max(map(len, traces.values())), "clock_ns": sc.get("clock_ns", CLK_NS),
        "markers": extras[0] if extras else [], "engine": engine, "edges": edges,
        "replies": extras[2] if len(extras) > 2 else [],
        "traces": {k: runlength(v) for k, v in traces.items()},
        "decoded": decoded, "match": bool(match), "sent": fmt(data),
        "retired": sum(1 for r in c.retired if r["engine"] == engine),
        "state": {"PC": e.pc, "X": e.x, "Y": e.y,
                  "IRQ_FLAGS": c.read_reg(R.GLOBAL["IRQ_FLAGS"])},
    })


if __name__ == "__main__":
    names = sys.argv[1:] or list(SCENARIOS)
    for n in names:
        sc = SCENARIOS[n]
        r = json.loads(run(n, scenario_source(n), sc["data"], sc["cycles"]))
        print(n, "ok" if r["ok"] else r["errors"], r.get("decoded"), "match" if r.get("match") else "MISMATCH")
