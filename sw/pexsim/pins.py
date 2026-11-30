"""Pin subsystem (isa.md section 10): input synchronizers + filters, owners, one output register.

Pin indices: G0-G7 = uio[0..7], G8-G12 = ui_in[3..7], G13-G18 = uo_out[2..7], G19-G23 virtual.
"""

NPINS = 24
FILT_LEN = {0: 0, 1: 2, 2: 3, 3: 7}


class Pins:
    def __init__(self, n_engines):
        self.n_engines = n_engines
        # configuration (host registers)
        self.owner = [0] * NPINS
        self.od = 0                     # 8 bits, G0-G7
        self.inv = 0                    # 24 bits
        self.filt = [0] * NPINS         # 2-bit codes
        self.gpio_out = 0               # 24 bits
        self.gpio_oe = 0
        # input side state (registers)
        self.s1 = 0                     # first synchronizer flop, 24 bits
        self.s2 = 0                     # second flop = "synchronized" value
        self.f = 0                      # filter outputs
        self.fcnt = [0] * NPINS
        # output register (pad values)
        self.uio_out = 0
        self.uio_oe = 0
        self.uo_out = 0                 # includes bit 1 = IRQ pin, bit 0 = MISO (0)
        self.virt = 0                   # G19-G23 output register, bit i = G(19+i)

    # ---- host register views ----------------------------------------------------------
    def owner_reg(self, k):
        v = 0
        for i in range(5):
            p = 5 * k + i
            if p < NPINS:
                v |= self.owner[p] << (3 * i)
        return v

    def set_owner_reg(self, k, v):
        for i in range(5):
            p = 5 * k + i
            if p < NPINS:
                self.owner[p] = (v >> (3 * i)) & 7

    def filt_reg(self, k):
        return sum(self.filt[8 * k + i] << (2 * i) for i in range(8))

    def set_filt_reg(self, k, v):
        for i in range(8):
            self.filt[8 * k + i] = (v >> (2 * i)) & 3

    # ---- engine-visible input value ---------------------------------------------------
    def value(self, p):
        p %= NPINS
        src = self.f if self.filt[p] else self.s2
        return (src >> p) & 1

    def window(self, base, n):
        v = 0
        for i in range(n):
            v |= self.value(base + i) << i
        return v

    def synced_word(self):
        return sum(self.value(p) << p for p in range(NPINS))

    # ---- per-cycle --------------------------------------------------------------------
    def raw(self, ui_in, uio_in, loopback):
        """Raw (pre-synchronizer) value of every pin during this cycle."""
        r = 0
        for p in range(8):
            if loopback:
                b = (self.uio_out >> p) & 1 if (self.uio_oe >> p) & 1 else 1
            else:
                b = (uio_in >> p) & 1
            r |= b << p
        for i in range(5):
            src = self.uo_out >> (3 + i) if loopback else ui_in >> (3 + i)
            r |= (src & 1) << (8 + i)
        for i in range(6):
            r |= ((self.uo_out >> (2 + i)) & 1) << (13 + i)
        r |= self.virt << 19
        return r

    def next_outputs(self, engines, irq_level):
        """Value the output register will load at the end of this cycle."""
        uio_out = uio_oe = 0
        uo = (1 if irq_level else 0) << 1
        virt = 0
        for p in range(NPINS):
            o = self.owner[p]
            if o == 1:
                v, d = (self.gpio_out >> p) & 1, (self.gpio_oe >> p) & 1
            elif 2 <= o < 2 + self.n_engines:
                eng = engines[o - 2]
                po, pd = eng.pins_seen()
                v, d = (po >> p) & 1, (pd >> p) & 1
            else:
                continue                        # nobody: output 0, oe 0
            v ^= (self.inv >> p) & 1
            if p < 8:
                if (self.od >> p) & 1:
                    oe = 1 - v
                    uio_oe |= oe << p           # uio_out stays 0
                else:
                    uio_out |= v << p
                    uio_oe |= d << p
            elif p < 13:
                pass                            # input-only pins have no output
            elif p < 19:
                uo |= v << (p - 13 + 2)
            else:
                virt |= v << (p - 19)
        return uio_out, uio_oe, uo, virt

    def clock(self, raw, nxt):
        # filters see the synchronized value of this cycle
        for p in range(NPINS):
            s = (self.s2 >> p) & 1
            fv = (self.f >> p) & 1
            L = FILT_LEN[self.filt[p]]
            if L == 0 or s == fv:
                self.fcnt[p] = 0
                if L == 0:
                    self.f = (self.f & ~(1 << p)) | (s << p)
            else:
                self.fcnt[p] += 1
                if self.fcnt[p] >= L:
                    self.f ^= 1 << p
                    self.fcnt[p] = 0
        self.s2 = self.s1
        self.s1 = raw
        self.uio_out, self.uio_oe, self.uo_out, self.virt = nxt
