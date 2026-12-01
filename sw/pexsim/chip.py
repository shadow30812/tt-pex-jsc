"""Top level: engines, global state, host registers, cycle loop."""

from . import regs as R
from .engine import Engine
from .pins import Pins


class Chip:
    def __init__(self, n_engines=2, imem_depth=64, fifo_depth=4, has_codec=False, has_crc=True):
        """has_codec / has_crc: one bool for every engine, or a list with one per engine
        (isa.md build parameters: the hardened codec variant has the codec and no CRC in
        engine 1 only)."""
        assert 1 <= n_engines <= 4 and imem_depth & (imem_depth - 1) == 0 and imem_depth <= 64
        self.n_engines = n_engines
        self.imem_depth = imem_depth
        self.fifo_depth = fifo_depth
        per = lambda v: list(v) if isinstance(v, (list, tuple)) else [v] * n_engines
        self.has_codec = per(has_codec)
        self.has_crc = per(has_crc)
        self.engines = [Engine(self, e, imem_depth, fifo_depth, self.has_codec[e], self.has_crc[e])
                        for e in range(n_engines)]
        self.pins = Pins(n_engines)
        self.ctrl_en = 0                # 4 bits
        self.loopback = 0
        self.irq_en = 0
        self.irq_flags = 0
        self.irq_snap = 0               # IRQ_FLAGS as seen during the current cycle
        self.irq_set = self.irq_clr = 0
        self.irq_set_last = 0           # flags set by engines in the last cycle (set wins)
        self.cycle = 0
        self.retired = []

    @property
    def tstamp(self):
        return self.cycle & 0xFFFF

    # ------------------------------------------------------------------ program load
    def load(self, engine, words, start=0):
        """Write IMEM (regs.yaml prog_load). Refused (returns False) unless the engine is halted."""
        e = self.engines[engine]
        if e.running:
            return False
        for i, w in enumerate(words):
            e.imem[(start + i) % self.imem_depth] = w & 0xFFFF
        return True

    # ------------------------------------------------------------------ one cycle
    def step(self, ui_in=0, uio_in=0):
        pins = self.pins
        out = dict(uo_out=pins.uo_out, uio_out=pins.uio_out, uio_oe=pins.uio_oe)
        raw = pins.raw(ui_in, uio_in, self.loopback)
        nxt = pins.next_outputs(self.engines, self.irq_flags & self.irq_en)
        for e in self.engines:
            e.tx.begin_cycle()
            e.rx.begin_cycle()
            e.crc.begin_cycle()
            if e.codec:
                e.codec.begin_cycle()
        self.irq_snap = self.irq_flags
        self.irq_set = self.irq_clr = 0
        self._barrier()
        for e in self.engines:
            run = e.running
            e.timer_cycle()
            tick = e.divider() if (self.ctrl_en >> e.idx) & 1 else False
            if tick and run:
                e.tick()
        for e in self.engines:
            e.tx.commit()
            e.rx.commit()
            e.crc.clock()
            if e.codec:
                e.codec.clock(pins)
        self.irq_flags = ((self.irq_flags & ~self.irq_clr) | self.irq_set) & 0xFF
        self.irq_set_last = self.irq_set
        pins.clock(raw, nxt)
        self.cycle += 1
        return out

    def _barrier(self):
        """isa.md section 8: an arrived engine is released when every engine named in its own
        mask has arrived (engines that do not exist never arrive). An engine that is not
        running has not arrived, and its arrival bit clears (Q23)."""
        here = [e.arrival and e.running for e in self.engines]
        released = set()
        for e in self.engines:
            if not here[e.idx]:
                continue
            members = [j for j in range(4) if (e.sync_mask >> j) & 1]
            if all(j < self.n_engines and here[j] for j in members):
                released.add(e.idx)
        for e in self.engines:
            if not e.running:
                e.arrival = False
        for j in released:
            self.engines[j].arrival = False
            self.engines[j].sync_released = True

    def run(self, cycles, ui_in=0, uio_in=0):
        trace = []
        for _ in range(cycles):
            trace.append(self.step(ui_in, uio_in))
        return trace

    # ------------------------------------------------------------------ host registers
    def _status(self):
        halted = bkpt = trap = 0
        for k in range(4):
            if k < self.n_engines:
                e = self.engines[k]
                halted |= int(e.halted) << k
                bkpt |= e.st_bkpt << k
                trap |= e.st_trap << k
            else:
                halted |= 1 << k        # absent engines never run (Q22)
        return halted | bkpt << 4 | trap << 8

    def read_reg(self, addr):
        addr &= 0xFF
        if addr < R.ENGINE_BASE:
            name = R.GLOBAL_BY_ADDR.get(addr)
            p = self.pins
            v = {
                "ID": lambda: R.ID_VALUE,
                "VERSION": lambda: R.VERSION_VALUE,
                "CTRL": lambda: self.ctrl_en | self.loopback << 8,
                "STATUS": self._status,
                "IRQ_EN": lambda: self.irq_en,
                "IRQ_FLAGS": lambda: self.irq_flags,
                "TSTAMP": lambda: self.tstamp,
                "GPIO_OUT_LO": lambda: p.gpio_out & 0xFFFF,
                "GPIO_OUT_HI": lambda: p.gpio_out >> 16,
                "GPIO_OE_LO": lambda: p.gpio_oe & 0xFFFF,
                "GPIO_OE_HI": lambda: p.gpio_oe >> 16,
                "GPIO_IN_LO": lambda: p.synced_word() & 0xFFFF,
                "GPIO_IN_HI": lambda: p.synced_word() >> 16,
                "PIN_OD": lambda: p.od,
                "PIN_INV_LO": lambda: p.inv & 0xFFFF,
                "PIN_INV_HI": lambda: p.inv >> 16,
            }.get(name)
            if v is not None:
                return v()
            if name and name.startswith("PIN_OWNER"):
                return p.owner_reg(int(name[-1]))
            if name and name.startswith("PIN_FILT"):
                return p.filt_reg(int(name[-1]))
            return 0
        e_idx, off = divmod(addr - R.ENGINE_BASE, R.ENGINE_STRIDE)
        if e_idx >= self.n_engines:
            return 0
        e = self.engines[e_idx]
        name = R.ENGINE_BY_OFFSET.get(off)
        c = e.crc
        table = {
            "CLKDIV_INT": lambda: e.clkdiv_int,
            "CLKDIV_FRAC": lambda: e.clkdiv_frac,
            "WRAP": lambda: e.wrap_top | e.wrap_bottom << 6,
            "EXECCTRL": lambda: e.execctrl,
            "SHIFTCTRL": lambda: e.shiftctrl,
            "PINCTRL0": lambda: e.pinctrl0,
            "PINCTRL1": lambda: e.pinctrl1,
            "PC": lambda: e.pc, "X": lambda: e.x, "Y": lambda: e.y,
            "ISR": lambda: e.isr, "OSR": lambda: e.osr,
            "DBG": lambda: e.dbg_halt | e.bp_en << 2 | e.bp_addr << 3,
            "TMR_RELOAD0": lambda: e.tmr_reload[0],
            "TMR_RELOAD1": lambda: e.tmr_reload[1],
            "TMR_PRESCALE": lambda: e.tmr_prescale,
            "TXFIFO": lambda: 0,
            "RXFIFO": e.rx.host_pop,
            "FIFO_STAT": lambda: len(e.tx) | len(e.rx) << 4 | e.flag << 8 | e.isr_cnt << 9,
        }
        if e.has_crc:                   # without a CRC unit the CRC_* registers read 0
            table.update({"CRC_CFG": lambda: c.cfg,
                          "CRC_POLY_LO": lambda: c.poly & 0xFFFF,
                          "CRC_POLY_HI": lambda: c.poly >> 16,
                          "CRC_RESID_LO": lambda: c.resid & 0xFFFF,
                          "CRC_RESID_HI": lambda: c.resid >> 16,
                          "CRC_RESULT": c.result})
        k = e.codec
        if k:
            table.update({"CDC_CTRL": lambda: k.ctrl, "CDC_BITP": lambda: k.bitp,
                          "CDC_PINS": lambda: k.pins_reg, "CDC_SYNC": lambda: k.sync,
                          "CDC_SMASK": lambda: k.smask, "CDC_STAT": k.stat})
        fn = table.get(name)
        return fn() if fn else 0

    def write_reg(self, addr, value):
        addr &= 0xFF
        v = value & 0xFFFF
        p = self.pins
        if addr < R.ENGINE_BASE:
            name = R.GLOBAL_BY_ADDR.get(addr)
            if name == "CTRL":
                self.ctrl_en = v & 0xF
                self.loopback = (v >> 8) & 1
                for k in range(self.n_engines):
                    if (v >> (4 + k)) & 1:
                        self.engines[k].restart()
                if (v >> 10) & 1:
                    for e in self.engines:
                        e.div_cnt = e.div_acc = 0
            elif name == "STATUS":
                for k, e in enumerate(self.engines):
                    if (v >> (4 + k)) & 1:
                        e.st_bkpt = 0
                    if (v >> (8 + k)) & 1:
                        e.st_trap = 0
            elif name == "IRQ_EN":
                self.irq_en = v & 0xFF
            elif name == "IRQ_FLAGS":
                self.irq_flags &= ~(v & 0xFF & ~self.irq_set_last)    # set wins (5.13)
            elif name == "GPIO_OUT_LO":
                p.gpio_out = (p.gpio_out & ~0xFFFF) | v
            elif name == "GPIO_OUT_HI":
                p.gpio_out = (p.gpio_out & 0xFFFF) | (v & 0xFF) << 16
            elif name == "GPIO_OE_LO":
                p.gpio_oe = (p.gpio_oe & ~0xFFFF) | v
            elif name == "GPIO_OE_HI":
                p.gpio_oe = (p.gpio_oe & 0xFFFF) | (v & 0xFF) << 16
            elif name and name.startswith("PIN_OWNER"):
                k = int(name[-1])
                p.set_owner_reg(k, v & (0x0FFF if k == 4 else 0x7FFF))
            elif name == "PIN_OD":
                p.od = v & 0xFF
            elif name == "PIN_INV_LO":
                p.inv = (p.inv & ~0xFFFF) | v
            elif name == "PIN_INV_HI":
                p.inv = (p.inv & 0xFFFF) | (v & 0xFF) << 16
            elif name and name.startswith("PIN_FILT"):
                p.set_filt_reg(int(name[-1]), v)
            return
        e_idx, off = divmod(addr - R.ENGINE_BASE, R.ENGINE_STRIDE)
        if e_idx >= self.n_engines:
            return
        e = self.engines[e_idx]
        name = R.ENGINE_BY_OFFSET.get(off)
        halted = e.halted
        if name == "CLKDIV_INT":
            e.clkdiv_int = v
        elif name == "CLKDIV_FRAC":
            e.clkdiv_frac = v & 0xFF
        elif name == "WRAP":
            e.wrap_top, e.wrap_bottom = v & 63, (v >> 6) & 63
        elif name == "EXECCTRL":
            e.execctrl = v & R.EXECCTRL_MASK
        elif name == "SHIFTCTRL":
            e.shiftctrl = v & R.SHIFTCTRL_MASK
        elif name == "PINCTRL0":
            e.pinctrl0 = v & R.PINCTRL0_MASK
        elif name == "PINCTRL1":
            e.pinctrl1 = v & R.PINCTRL1_MASK
        elif name in ("PC", "X", "Y", "ISR", "OSR"):
            if not halted:
                return                                      # rwh: ignored while running
            if name == "PC":
                e.pc = v & (self.imem_depth - 1)
                e.attempted = False
                e.bp_skip = False
            else:
                setattr(e, name.lower(), v)
        elif name == "DBG":
            was = e.dbg_halt
            e.dbg_halt = v & 1
            e.bp_en = (v >> 2) & 1
            e.bp_addr = (v >> 3) & 63
            if e.dbg_halt and not was:
                e.halt_now()
            if not e.dbg_halt:
                e.stepping = False
            if (v >> 1) & 1 and e.dbg_halt and halted:
                e.stepping = True
                e.step_need_retire = True
        elif name == "TMR_RELOAD0":
            e.tmr_reload[0] = v
        elif name == "TMR_RELOAD1":
            e.tmr_reload[1] = v
        elif name == "TMR_PRESCALE":
            e.tmr_prescale = v
        elif name == "TXFIFO":
            e.tx.host_push(v)
        elif name and name.startswith("CRC_") and not e.has_crc:
            pass                        # no CRC unit: writes are ignored
        elif name == "CRC_CFG":
            e.crc.cfg = v & R.CRC_CFG_MASK
        elif name == "CRC_POLY_LO":
            e.crc.poly = (e.crc.poly & ~0xFFFF) | v
        elif name == "CRC_POLY_HI":
            e.crc.poly = (e.crc.poly & 0xFFFF) | v << 16
        elif name == "CRC_RESID_LO":
            e.crc.resid = (e.crc.resid & ~0xFFFF) | v
        elif name == "CRC_RESID_HI":
            e.crc.resid = (e.crc.resid & 0xFFFF) | v << 16
        elif e.codec and name == "CDC_CTRL":
            e.codec.ctrl = v & 0x0FFF
        elif e.codec and name == "CDC_BITP":
            e.codec.bitp = v
        elif e.codec and name == "CDC_PINS":
            e.codec.pins_reg = v & 0x03FF
        elif e.codec and name == "CDC_SYNC":
            e.codec.sync = v
        elif e.codec and name == "CDC_SMASK":
            e.codec.smask = v

    # ------------------------------------------------------------------ conveniences
    def reg(self, name, e=None):
        return self.read_reg(R.addr(name, e))

    def set(self, name, value, e=None):
        self.write_reg(R.addr(name, e), value)
