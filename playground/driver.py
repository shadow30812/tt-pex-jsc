"""PEX playground: assemble a program with pexasm and run it on pexsim, in the browser (Pyodide)
or locally. Each scenario is the pin setup and bus model of a test in sw/tests; only the
program text comes from the page, so an edit to the firmware shows up on the pins.

    cd playground && python driver.py uart_tx        # local check, prints a summary
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "py"), os.path.join(HERE, "..", "sw")):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

import pexasm  # noqa: E402
from pexsim import Chip  # noqa: E402
from pexsim import regs as R  # noqa: E402

CLK_HZ = 40e6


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


def decode_spi(sck, mosi):
    bits, out = [], []
    for t in range(1, len(sck)):
        if sck[t] and not sck[t - 1]:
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
    ns = 1e9 / CLK_HZ
    while t < len(wave):
        if wave[t]:
            s = t
            while t < len(wave) and wave[t]:
                t += 1
            bits.append(1 if (t - s) * ns > 625 else 0)
        t += 1
    return bits


# ------------------------------------------------------------------------- scenarios
def run_uart_tx(prog, data, cycles):
    c = Chip()
    install(c, 0, prog, CLKDIV_INT=3, PINCTRL0=R.pinctrl0(out_base=13, out_count=1),
            PINCTRL1=R.pinctrl1(ss_base=13))
    owner(c, 13, 2)
    q, tx = list(data), []
    for _ in range(cycles):
        if q and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), q.pop(0))
        tx.append(uo(c.step(0, 0), 13))
    got = decode_uart(tx, 12)
    return c, {"G13 TX": tx}, f"UART decoder (12 cycles a bit): {fmt(got)}", got == list(data)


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
    install(c, 0, prog, CLKDIV_INT=5, PINCTRL1=R.pinctrl1(ss_base=14))      # 8 MHz ticks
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
        bits = [0] + [b >> k & 1 for k in range(8)] + [1 - bin(b).count("1") % 2, 1]
        for v in bits:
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
    got, bad = [], 0
    for w in words:
        bits = [w >> (5 + i) & 1 for i in range(11)]
        good = bits[0] == 0 and bits[10] == 1 and sum(bits[1:10]) % 2 == 1
        bad += not good
        got.append(w >> 6 & 0xFF)
    n = min(cycles, len(clk))
    return c, {"G8 CLK": clk[:n], "G9 DATA": dat[:n]}, (
        f"RX FIFO bytes ((word >> 6) & 0xFF): {fmt(got)}"
        + (f"   {bad} frame(s) with bad start/parity/stop" if bad else "")), got == list(data) and not bad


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
                   data="0xFF 0x00 0x80", cycles=1400,
                   note="One LED: G, R, B, MSB first, 8 MHz ticks (CLKDIV 5 at 40 MHz). A 1 is a long high pulse."),
    "ps2_rx": dict(title="PS/2 keyboard receiver", firmware="ps2_rx", run=run_ps2,
                   data="0x4D 0xF0 0x4D", cycles=950,
                   note="The page plays a keyboard on G8 CLK / G9 DATA (24 cycles a bit; real keyboards are much slower, the program only waits for edges). 0x4D is 'p' pressed, 0xF0 0x4D released. Each RX word holds one 11-bit frame in [15:5]."),
    "logic_analyzer": dict(title="Logic analyzer", firmware="logic_analyzer", run=run_la,
                           data="6 4 5 1 3 7 2", cycles=520,
                           note="The page sets G8..G10 to each value below (bits 2..0 = G10..G8) every 60 cycles; the engine records (TSTAMP, levels) for every change. Watch the time stamps: exactly 60 cycles apart."),
}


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
                        "note": v["note"], "source": firmware_text(v["firmware"])}
                       for k, v in SCENARIOS.items()])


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
        c, traces, decoded, match = sc["run"](prog, data, cycles)
    except Exception as e:
        return json.dumps({"ok": False, "errors": [f"simulation: {type(e).__name__}: {e}"],
                           "listing": listing})
    e0 = c.engines[0]
    return json.dumps({
        "ok": True, "listing": listing, "warnings": prog.warnings,
        "timing": prog.timing_report, "config": {k: f"0x{v:04X}" for k, v in prog.config.items()},
        "cycles": cycles, "traces": {k: runlength(v) for k, v in traces.items()},
        "decoded": decoded, "match": bool(match), "sent": fmt(data),
        "retired": sum(1 for r in c.retired if r["engine"] == 0),
        "state": {"PC": e0.pc, "X": e0.x, "Y": e0.y,
                  "IRQ_FLAGS": c.read_reg(R.GLOBAL["IRQ_FLAGS"])},
    })


if __name__ == "__main__":
    names = sys.argv[1:] or list(SCENARIOS)
    for n in names:
        sc = SCENARIOS[n]
        r = json.loads(run(n, firmware_text(sc["firmware"]), sc["data"], sc["cycles"]))
        print(n, "ok" if r["ok"] else r["errors"], r.get("decoded"), "match" if r.get("match") else "MISMATCH")
