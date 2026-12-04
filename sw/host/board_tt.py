"""Tiny Tapeout demo board glue for PEX (MicroPython on the board's RP2350).

Uses the Tiny Tapeout SDK (github.com/TinyTapeout/tt-micropython-firmware): DemoBoard,
shuttle.<project>.enable(), clock_project_PWM(), reset_project(), ui_in[i] / uo_out[i].
The SDK API was taken from its README (2026-12); check it against the firmware version on
your board before the first run (docs/bringup.md step 1).

Copy pex_host.py, this file and the firmware *_config.py files you need to the board, then:

    import board_tt
    pex = board_tt.connect(fclk=10_000_000)
    board_tt.demo_uart_loopback(pex)
"""
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode

import pex_host

PROJECT = "tt_um_shadow30812_pex"
SCK, CS_N, MOSI = 0, 1, 2          # ui_in bits (info.yaml pinout)
MISO = 0                           # uo_out bit


def connect(fclk=10_000_000):
    """Select PEX, clock it at fclk, reset it, return a PexHost (ID checked)."""
    tt = DemoBoard.get()
    tt.mode = RPMode.ASIC_RP_CONTROL                   # the RP2350 drives ui_in
    getattr(tt.shuttle, PROJECT).enable()
    tt.clock_project_PWM(fclk)
    tt.ui_in.value = 1 << CS_N                         # CS_N idle high, SCK low
    tt.reset_project(True)
    tt.reset_project(False)

    def set_pin(bit):
        def f(v):
            tt.ui_in[bit] = v
        return f

    xfer = pex_host.bitbang_xfer(set_pin(SCK), set_pin(MOSI), lambda: tt.uo_out[MISO],
                                 set_pin(CS_N))
    pex = pex_host.PexHost(xfer)
    pex.fclk = fclk
    pex.tt = tt
    print("PEX version", pex.check_id())
    return pex


def demo_uart_loopback(pex, msg=b"Hello from PEX"):
    """uart_tx on engine 0 (G14 = uo_out[3]) into uart_rx on engine 1 (G8) through the
    chip's internal loopback; no wiring needed. Prints what comes back."""
    import uart_rx_config as RX
    import uart_tx_config as TX
    baud = 9600
    ri, rf = pex_host.clkdiv(pex.fclk, 8 * baud)
    ti, tf = pex_host.clkdiv(pex.fclk, 4 * baud)
    pex.install(1, RX.WORDS, RX.CONFIG, CLKDIV_INT=ri, CLKDIV_FRAC=rf)
    pex.install(0, TX.WORDS, TX.CONFIG, pins=[14], CLKDIV_INT=ti, CLKDIV_FRAC=tf,
                PINCTRL0=14 << 5 | 1 << 10, PINCTRL1=14 << 8)
    pex.write(pex_host.CTRL, pex.read(pex_host.CTRL) | 1 << 8)
    got = bytearray()
    for i in range(0, len(msg), 4):
        chunk = msg[i:i + 4]
        pex.send(0, list(chunk))
        got += bytes(w >> 8 & 0xFF for w in pex.receive(1, len(chunk)))
    print("sent", msg, "received", bytes(got))
    return bytes(got) == msg


def demo_nec_tx(pex, addr=0x00, cmd=0x45):
    """NEC infrared frame on G14 = uo_out[3] (drive an IR LED through a transistor)."""
    import nec_tx_config as TX
    i, f = pex_host.clkdiv(pex.fclk, 3 * 38_000)
    pre = 63
    reload = int(0.108 * pex.fclk / (pre + 1))
    pex.install(0, TX.WORDS, TX.CONFIG, pins=[14], CLKDIV_INT=i, CLKDIV_FRAC=f,
                TMR_PRESCALE=pre, TMR_RELOAD0=min(reload, 0xFFFF))
    pex.send(0, [addr | (~addr & 0xFF) << 8, cmd | (~cmd & 0xFF) << 8])


def ws2812_words(leds):
    """[(r, g, b)] -> TX words for sw/firmware/ws2812: G R B, 12 bits per word in [15:4]."""
    out = []
    for r, g, b in leds:
        v = g << 16 | r << 8 | b
        out += [(v >> 12) << 4, (v & 0xFFF) << 4]
    return out


def demo_ws2812(pex, leds=((32, 0, 0), (0, 0, 32))):
    """WS2812 LEDs on G14 = uo_out[3] (5 V strips need a 3.3 V to 5 V buffer on the data line).
    The firmware needs 8 MHz ticks. Use a project clock of 24 or 32 MHz for an integer
    divider. At the submitted nominal 37 MHz clock, the fractional divider adds up to
    one cycle of jitter per edge. A line pause over 50 us
    latches the LEDs, and a bit-banged host is far too slow to refill the FIFO in time, so
    this loads up to 4 words (2 LEDs) before starting the engine. Longer strips need a host
    SPI of a few Mbit/s (hardware or PIO SPI) that streams with pex.send()."""
    import ws2812_config as P
    words = ws2812_words(leds)
    if len(words) > 4:
        raise ValueError("2 LEDs at most with a bit-banged host; see the docstring")
    i, f = pex_host.clkdiv(pex.fclk, 8_000_000)
    pex.install(0, P.WORDS, P.CONFIG, pins=[14], run=False, CLKDIV_INT=i, CLKDIV_FRAC=f,
                PINCTRL1=14 << 8)
    pex.push(0, words)
    pex.run(0)


def demo_nec_rx(pex, frames=1, pin=0):
    """NEC receiver reading an IR receiver module (TSOP38238) on G<pin>. The default is
    G0 = uio[0] on the bidirectional Pmod: in ASIC_RP_CONTROL mode the RP2350 drives ui_in,
    so an external signal cannot use G8-G12 there. Unowned pins are inputs. Returns
    [(addr, cmd)]."""
    import nec_rx_config as RX
    i, f = pex_host.clkdiv(pex.fclk, 16 / 562.5e-6)
    cfg = dict(RX.CONFIG)
    cfg["PINCTRL0"] = (cfg.get("PINCTRL0", 0) & ~31) | pin             # in_base
    cfg["EXECCTRL"] = (cfg["EXECCTRL"] & ~(31 << 5)) | pin << 5        # jmp_pin
    pex.install(1, RX.WORDS, cfg, CLKDIV_INT=i, CLKDIV_FRAC=f)
    out = []
    for _ in range(frames):
        a, c = pex.receive(1, 2)
        if (a ^ a >> 8) & 0xFF != 0xFF or (c ^ c >> 8) & 0xFF != 0xFF:
            print("inverse check failed", hex(a), hex(c))
        out.append((a & 0xFF, c & 0xFF))
    return out
