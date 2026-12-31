"""PEX host driver: talks to the chip over its SPI link (docs/regs.yaml host_spi).

Runs on MicroPython (the Tiny Tapeout demo board's RP2350) and on CPython (tests use it against
the golden model, sw/tests/test_host_driver.py). It needs only one function from the board:

    xfer(out: bytes) -> bytes     one SPI mode-0 frame: CS_N low, clock out `out` MSB first,
                                  return the bytes read on MISO, CS_N high.

`bitbang_xfer()` builds one from four pin functions, for boards where the chip's SPI pins are
not on a hardware SPI block (the demo board's ui_in/uo_out). See docs/bringup.md.

Program images come from pexasm: the `WORDS` and `CONFIG` of a generated `*_config.py`
(copy it to the board next to this file) or a Program object (`.words`, `.config`).
"""

# Register map (docs/regs.yaml; sw/regs/pex_regs.py is the generated full list)
ID, VERSION, CTRL, STATUS, IRQ_EN, IRQ_FLAGS, TSTAMP = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06
GPIO_OUT_LO, GPIO_OUT_HI, GPIO_OE_LO, GPIO_OE_HI, GPIO_IN_LO, GPIO_IN_HI = range(0x08, 0x0E)
PIN_OWNER0, PIN_OD, PIN_INV_LO, PIN_INV_HI, PIN_FILT0 = 0x10, 0x18, 0x19, 0x1A, 0x1B
ENGINE_BASE, ENGINE_STRIDE = 0x40, 0x20
ENG = {"CLKDIV_INT": 0x00, "CLKDIV_FRAC": 0x01, "WRAP": 0x02, "EXECCTRL": 0x03,
       "SHIFTCTRL": 0x04, "PINCTRL0": 0x05, "PINCTRL1": 0x06, "PC": 0x07, "X": 0x08, "Y": 0x09,
       "ISR": 0x0A, "OSR": 0x0B, "DBG": 0x0C, "TMR_RELOAD0": 0x0D, "TMR_RELOAD1": 0x0E,
       "TMR_PRESCALE": 0x0F, "TXFIFO": 0x10, "RXFIFO": 0x11, "FIFO_STAT": 0x12,
       "CDC_CTRL": 0x13, "CDC_BITP": 0x14, "CDC_PINS": 0x15, "CDC_SYNC": 0x16,
       "CDC_SMASK": 0x17, "CDC_STAT": 0x18, "CRC_CFG": 0x1A, "CRC_POLY_LO": 0x1B,
       "CRC_POLY_HI": 0x1C, "CRC_RESID_LO": 0x1D, "CRC_RESID_HI": 0x1E, "CRC_RESULT": 0x1F}
N_ENGINES, IMEM_WORDS = 2, 64
CHIP_ID = 0x5045
OWNER_NONE, OWNER_HOST = 0, 1            # 2 + e = engine e


class PexError(Exception):
    pass


def _check_engine(e):
    if not isinstance(e, int) or not 0 <= e < N_ENGINES:
        raise ValueError("engine index must be 0 or 1")


def _check_pin(pin):
    if type(pin) is not int or not 0 <= pin < 24:
        raise ValueError("pin must be in G0..G23")


def _program_words(words, start):
    words = tuple(words)
    if not isinstance(start, int) or not 0 <= start < IMEM_WORDS:
        raise ValueError("program start must be in 0..63")
    if not 1 <= len(words) <= IMEM_WORDS - start:
        raise ValueError("program must fit in the 64-word IMEM")
    if any(not isinstance(w, int) or not 0 <= w <= 0xFFFF for w in words):
        raise ValueError("program words must be unsigned 16-bit integers")
    return words


def _check_divider(name, value):
    # INT=0 is a valid register encoding (hardware treats it as 1).
    limit = {"CLKDIV_INT": 0xFFFF, "CLKDIV_FRAC": 0xFF}.get(name)
    if limit is not None and (not isinstance(value, int) or not 0 <= value <= limit):
        raise ValueError("%s must be in 0..%d" % (name, limit))


def _deadline(timeout, now, ticks_diff):
    if timeout is None:
        return None
    if not callable(now):
        raise ValueError("timeout requires a clock function (now)")
    if not timeout >= 0:
        raise ValueError("timeout must be nonnegative")
    start = now()
    if ticks_diff is None:
        # Ordinary monotonic clocks do not wrap. MicroPython's ticks_ms does.
        try:
            from time import ticks_diff
        except ImportError:
            def ticks_diff(end, start):
                return end - start
    return lambda: ticks_diff(now(), start) >= timeout


def _words(ws):
    out = bytearray()
    for w in ws:
        out.append((w >> 8) & 0xFF)
        out.append(w & 0xFF)
    return out


def bitbang_xfer(set_sck, set_mosi, get_miso, set_cs, delay=None):
    """SPI mode 0 from pin functions (each takes or returns 0/1). The chip samples its inputs
    with fclk, so each SCK half period must be at least 4 fclk cycles (SCK <= fclk/8);
    MicroPython bit-banging is far slower than that. `delay()` is called every half period."""
    def xfer(out):
        set_cs(0)
        # Give the synchronizer a full SCK period before sampling status.
        if delay:
            delay()
            delay()
        got = bytearray()
        for b in out:
            v = 0
            for i in range(7, -1, -1):
                set_mosi((b >> i) & 1)
                if delay:
                    delay()
                v = (v << 1) | get_miso()        # MISO changes after the falling edge
                set_sck(1)
                if delay:
                    delay()
                set_sck(0)
            got.append(v)
        if delay:
            delay()
        set_cs(1)
        if delay:
            delay()
            delay()
        return bytes(got)
    return xfer


class PexHost:
    def __init__(self, xfer):
        self.xfer = xfer
        self.last_status = None

    # ---- raw frames -------------------------------------------------------------------------
    def _frame(self, out):
        got = self.xfer(bytes(out))
        self.last_status = got[0]
        if got[0] >> 4 != 0b1010:
            raise PexError("bad status byte 0x%02x: MISO stuck or chip not selected" % got[0])
        return got

    def read(self, addr, n=1):
        """Read complete words. Use pop() for explicit RX FIFO transfers."""
        if (not isinstance(addr, int) or not isinstance(n, int)
                or not 0 <= addr <= 255 or not 1 <= n <= 256 - addr):
            raise ValueError("register read requires a nonempty, nonwrapping range")
        # M6 prefetches the next register even after the final word. Reading
        # write-only TXFIFO also pops RXFIFO, including at the end of a dump.
        for engine in range(N_ENGINES):
            if addr <= self.ereg(engine, "TXFIFO") < addr + n:
                raise ValueError("skip write-only TXFIFO to avoid consuming RXFIFO")
        got = self._frame(bytes([0x00, addr, 0]) + bytes(2 * n))
        ws = [got[3 + 2 * i] << 8 | got[4 + 2 * i] for i in range(n)]
        return ws if n > 1 else ws[0]

    def write(self, addr, *words):
        for offset, value in enumerate(words):
            bank_offset = addr + offset - ENGINE_BASE
            if 0 <= bank_offset < N_ENGINES * ENGINE_STRIDE:
                reg = bank_offset % ENGINE_STRIDE
                if reg <= 1:
                    _check_divider("CLKDIV_INT" if reg == 0 else "CLKDIV_FRAC", value)
        self._frame(bytes([0x40, addr]) + _words(words))

    def load(self, e, words, start=0):
        """Program load; the engine must be halted (it is after reset)."""
        _check_engine(e)
        words = _program_words(words, start)
        self._frame(bytes([0x80 | e << 4, start]) + _words(words))
        if self.status_err():
            raise PexError("program load refused: is engine %d halted?" % e)

    def push(self, e, words):
        """Words into engine e's TX FIFO (a word arriving when the FIFO is full is dropped)."""
        _check_engine(e)
        self._frame(bytes([0xC0 | e << 4]) + _words(words))

    def pop(self, e, n):
        """Pop n words from engine e's RX FIFO; returns (level before, words)."""
        _check_engine(e)
        got = self._frame(bytes([0xC8 | e << 4, 0]) + bytes(2 * n))
        return got[1], [got[2 + 2 * i] << 8 | got[3 + 2 * i] for i in range(n)]

    def status_err(self):
        """err bit of the status byte: the previous frame had an error."""
        self._frame(bytes([0x00, ID, 0, 0, 0]))
        return bool(self.last_status & 4)

    # ---- engine helpers ---------------------------------------------------------------------
    @staticmethod
    def ereg(e, name):
        _check_engine(e)
        return ENGINE_BASE + ENGINE_STRIDE * e + ENG[name]

    def ewrite(self, e, name, value):
        self.write(self.ereg(e, name), value)

    def eread(self, e, name):
        return self.read(self.ereg(e, name))

    def check_id(self):
        v = self.read(ID)
        if v != CHIP_ID:
            raise PexError("ID reads 0x%04x, expected 0x%04x" % (v, CHIP_ID))
        return self.read(VERSION)

    def set_owner(self, pin, code):
        """PIN_OWNER code: 0 nobody, 1 host GPIO, 2 + e engine e."""
        _check_pin(pin)
        if type(code) is not int or not 0 <= code < 2 + N_ENGINES:
            raise ValueError("owner must be 0, 1, 2 or 3")
        reg = PIN_OWNER0 + pin // 5
        sh = 3 * (pin % 5)
        self.write(reg, (self.read(reg) & ~(7 << sh)) | code << sh)

    def enable(self, mask):
        self.write(CTRL, (self.read(CTRL) & ~0xF) | mask)

    def halt(self, e):
        self.ewrite(e, "DBG", 1)

    def run(self, e):
        self.ewrite(e, "DBG", 0)

    def install(self, e, words, config, pins=(), run=True, **regs):
        """Halt engine e, load a pexasm program and its CONFIG, write extra registers (NAME=v),
        give it `pins`, set PC = 0, enable and (by default) run it."""
        words, settings = self._install_args(e, words, config, regs)
        pins = tuple(pins)
        for p in pins:
            _check_pin(p)
        self._configure_program(e, words, settings)
        for p in pins:
            self.set_owner(p, 2 + e)
        self.enable((self.read(CTRL) & 0xF) | 1 << e)
        if run:
            self.run(e)

    @staticmethod
    def _install_args(e, words, config, regs):
        _check_engine(e)
        words = _program_words(words, 0)
        settings = list(config.items()) + list(regs.items())
        for name, value in settings:
            if name not in ENG:
                raise ValueError("unknown engine register: %s" % name)
            _check_divider(name, value)
        return words, settings

    def _configure_program(self, e, words, settings):
        self.halt(e)
        self.load(e, words)
        for name, value in settings:
            self.ewrite(e, name, value)
        self.ewrite(e, "PC", 0)

    def install_open_drain(self, e, words, config, pins, run=True, **regs):
        """Install firmware whose first instruction releases all requested lines
        and advances to PC 1 without delay (as in the I2C examples).

        Pins must be unowned, non-inverted G0-G7 with external pull-ups. The
        engine executes just that first instruction before claiming the pins.
        With run=False it remains halted and the pins remain unowned. Call this
        helper with run=True to initialize and claim them when ready.
        """
        words, settings = self._install_args(e, words, config, regs)
        if any(name == "DBG" for name, _ in settings):
            raise ValueError("open-drain installation controls the DBG register")
        pins = tuple(pins)
        if not pins or any(type(p) is not int or not 0 <= p < 8 for p in pins):
            raise ValueError("open-drain installation needs pins in G0..G7")
        mask = sum(1 << p for p in set(pins))
        if self.read(PIN_INV_LO) & mask:
            raise ValueError("open-drain installation requires non-inverted pins")
        for p in pins:
            reg, offset = divmod(p, 5)
            if (self.read(PIN_OWNER0 + reg) >> (3 * offset)) & 7:
                raise ValueError("open-drain installation requires unowned pins")
        self._configure_program(e, words, settings)
        self.write(PIN_OD, self.read(PIN_OD) | mask)
        self.enable((self.read(CTRL) & 0xF) | 1 << e)
        if not run:
            return

        self.ewrite(e, "DBG", 3)  # halt + single step
        for _ in range(1024):
            if self.eread(e, "PC") == 1:
                break
        else:
            self.halt(e)
            raise PexError("open-drain initialization did not advance to PC 1")
        for p in pins:
            self.set_owner(p, 2 + e)
        self.run(e)

    def tx_level(self, e):
        return self.eread(e, "FIFO_STAT") & 0xF

    def rx_level(self, e):
        return self.eread(e, "FIFO_STAT") >> 4 & 0xF

    def send(self, e, words, depth=4, timeout=None, now=None, ticks_diff=None):
        """Send words with FIFO flow control and an optional deadline for waits.

        Pass a monotonic clock as now, or use MicroPython's ticks_ms. For other
        wrapping clocks pass ticks_diff(end, start). Units match now().
        """
        _check_engine(e)
        if not isinstance(depth, int) or not 1 <= depth <= 4:
            raise ValueError("FIFO depth must be in 1..4")
        expired = _deadline(timeout, now, ticks_diff)
        for i, w in enumerate(words):
            while self.tx_level(e) >= depth:
                if expired is not None and expired():
                    raise PexError("TX timeout after %d words" % i)
            self.push(e, [w])

    def receive(self, e, n, timeout=None, now=None, ticks_diff=None):
        """Collect n RX words. Timeout and clock arguments work as in send()."""
        _check_engine(e)
        expired = _deadline(timeout, now, ticks_diff)
        out = []
        while len(out) < n:
            k = min(self.rx_level(e), n - len(out))
            if k:
                out += self.pop(e, k)[1]
            elif expired is not None and expired():
                raise PexError("RX timeout: %d of %d words" % (len(out), n))
        return out

    def irq_flags(self, clear=0):
        f = self.read(IRQ_FLAGS)
        if clear:
            self.write(IRQ_FLAGS, f & clear)
        return f

    def gpio(self, pin, value=None):
        """Host GPIO: the pin must be owned by the host (code 1). value None = read."""
        lo_hi = 0 if pin < 16 else 1
        bit = 1 << (pin % 16)
        if value is None:
            return self.read(GPIO_IN_LO + lo_hi) >> (pin % 16) & 1
        out = self.read(GPIO_OUT_LO + lo_hi)
        self.write(GPIO_OUT_LO + lo_hi, out | bit if value else out & ~bit)
        oe = self.read(GPIO_OE_LO + lo_hi)
        self.write(GPIO_OE_LO + lo_hi, oe | bit)


def clkdiv(fclk, tick_hz):
    """CLKDIV_INT, CLKDIV_FRAC for a tick rate (isa.md 3)."""
    if not (0 < tick_hz <= fclk < float("inf")):
        raise ValueError("clock and tick rate must be positive, with tick rate <= clock")
    divider = fclk / tick_hz
    if divider > 0xFFFF + 255 / 256:
        raise ValueError("tick rate is too low for the 16.8-bit divider")
    return divmod(int(round(divider * 256)), 256)
