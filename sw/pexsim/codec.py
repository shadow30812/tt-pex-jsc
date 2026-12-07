"""Line codec of one engine (isa.md section 13), cycle by cycle.

The engine sees the codec through start-of-cycle values (txn0, rxn0, ...) and records what
its instruction does (bits in or out, a command); `clock()` then advances the codec by one
cycle and applies those actions, exactly as the edge does in the RTL.
"""

OFF, HUNT, ACTIVE, ENDED = 0, 1, 2, 3
NRZ, NRZI, MANCH = 0, 1, 2
REL, SYM_J, SYM_K, SYM_SE0 = 0, 1, 2, 3


class Codec:
    def __init__(self):
        # host registers
        self.ctrl = 0
        self.bitp = 0
        self.pins_reg = 0
        self.sync = 0
        self.smask = 0
        self.reset_state()
        self.begin_cycle()

    def reset_state(self):
        # transmitter
        self.txb = 0
        self.txn = 0
        self.busy = 0
        self.tacc = 0
        self.lvl = 0
        self.trun = 0
        self.tlast = 0
        self.stuff = 0
        self.eop_req = 0
        self.eop = 0
        self.md = 0
        self.underrun = 0
        self.sym = REL
        self.tv = 0                 # level being sent
        self.tse0 = 0               # sending SE0
        # receiver
        self.rstate = OFF
        self.seen = 0
        self.racc = 0
        self.pl = 0
        self.rrun = 0
        self.rlast = 0
        self.hist = 0xFFFF
        self.rxb = 0
        self.rxn = 0
        self.stuff_err = 0
        self.overrun = 0
        self.lq = 0

    # ------------------------------------------------------------------ config fields
    en = property(lambda s: s.ctrl & 1)
    coding = property(lambda s: (s.ctrl >> 1) & 3 if (s.ctrl >> 1) & 3 != 3 else NRZ)
    diff = property(lambda s: (s.ctrl >> 3) & 1)
    stuff_en = property(lambda s: (s.ctrl >> 4) & 1)
    stuff_equal = property(lambda s: (s.ctrl >> 5) & 1)
    stuff_n = property(lambda s: ((s.ctrl >> 6) & 7) + 1)
    idle_drive = property(lambda s: (s.ctrl >> 9) & 1)
    idle_level = property(lambda s: (s.ctrl >> 10) & 1)
    inv = property(lambda s: (s.ctrl >> 11) & 1)
    tx_pin = property(lambda s: (s.pins_reg & 31) % 24)
    rx_pin = property(lambda s: ((s.pins_reg >> 5) & 31) % 24)

    def stat(self):
        return (self.txn | self.rxn << 5 | self.busy << 10 | self.rstate << 11
                | self.stuff_err << 13 | self.overrun << 14 | self.underrun << 15)

    # ------------------------------------------------------------------ line output
    def drive(self):
        """(drive, value of pin p, value of pin p+1) from the current registers."""
        il = self.idle_level
        if self.busy:
            if self.tse0:
                return 1, 0, 0
            return 1, self.tv, 1 - self.tv
        if self.sym == SYM_SE0:
            return 1, 0, 0
        if self.sym == SYM_K:
            return 1, 1 - il, il
        return int(self.sym == SYM_J or bool(self.idle_drive)), il, 1 - il

    def override(self, pin_out, pin_dir):
        """The engine's pin_out / pin_dir as the pin subsystem sees them (13.2)."""
        if not self.en:
            return pin_out, pin_dir
        d, vp, vn = self.drive()
        pins = [(self.tx_pin, vp)]
        if self.diff:
            pins.append(((self.tx_pin + 1) % 24, vn))
        for p, v in pins:
            pin_out = (pin_out & ~(1 << p)) | (v << p)
            pin_dir = (pin_dir & ~(1 << p)) | (d << p)
        return pin_out, pin_dir

    # ------------------------------------------------------------------ engine view
    def begin_cycle(self):
        self.txn0 = self.txn
        self.rxn0 = self.rxn
        self.rstate0 = self.rstate
        self.eop_req0 = self.eop_req
        self.put = []               # bits appended by out codec, line order
        self.take = 0               # bits taken by in codec
        self.cmd = None             # (op, arg) of a codec instruction

    def tx_room(self):
        return 16 - self.txn0

    def rx_peek(self, n):
        """The n oldest received bits, oldest first."""
        return [(self.rxb >> i) & 1 for i in range(n)]

    def events(self, pins):
        """WAIT event 3-8 values (13.6), from start-of-cycle state."""
        se0 = 0
        if self.en and self.diff:
            p = self.tx_pin
            se0 = int(not pins.value(p) and not pins.value((p + 1) % 24))
        return [int(not self.busy and self.txn0 == 0 and not self.eop_req0),
                int(self.rstate0 == ACTIVE), int(self.rstate0 == ENDED),
                int(self.stuff_err or self.overrun), se0, int(self.rxn0 >= 8)]

    # ------------------------------------------------------------------ one cycle
    def count(self, bit, run, last):
        if self.stuff_equal:
            run = min(run + 1, 15) if (run != 0 and bit == last) else 1
        else:
            run = min(run + 1, 15) if bit else 0
        return run, bit

    def clock(self, pins):
        if not self.en:
            self.reset_state()
            self.lq = 0
            return
        driving = self.drive()[0]   # The receiver sees the current cycle's drive state.
        self._tx_cycle()
        self._rx_cycle(pins, driving)
        self._apply_engine()

    def _send(self, bit):
        d = bit ^ self.inv
        self.tse0 = 0
        if self.coding == NRZI:
            if not d:
                self.lvl ^= 1
            self.tv = self.lvl
        elif self.coding == MANCH:
            self.tv = 1 - d
            self.md = d
        else:
            self.tv = d

    def _tx_cycle(self):
        P = self.bitp
        H = P >> 1
        slot = mid = False
        if self.busy:
            a = self.tacc + 16
            if a >= P:
                slot = True
                a -= P
            elif self.tacc < H <= a:
                mid = True
            self.tacc = a
        elif self.txn0 > 0 or self.eop_req0:
            self.busy = 1
            slot = True
            self.tacc = 0
            self.lvl = self.idle_level
            self.trun = 0
            self.underrun = 0
        L = 3 if self.diff else 1
        if slot:
            if self.eop == L:
                self.busy = 0
                self.eop = 0
                self.tacc = 0
            elif self.eop != 0:
                self.eop += 1
                self._eop_step()
            elif self.stuff:
                bit = 1 - self.tlast if self.stuff_equal else 0
                self.stuff = 0
                self._send(bit)
                self.trun, self.tlast = self.count(bit, self.trun, self.tlast)
            elif self.txn0 > 0:
                bit = self.txb & 1
                self.txb >>= 1
                self.txn -= 1
                self._send(bit)
                self.trun, self.tlast = self.count(bit, self.trun, self.tlast)
                if self.stuff_en and self.trun == self.stuff_n:
                    self.stuff = 1
            else:
                if not self.eop_req0:
                    self.underrun = 1
                self.eop_req = 0
                self.eop = 1
                self._eop_step()
        if mid and self.coding == MANCH and self.eop == 0:
            self.tv = self.md

    def _eop_step(self):
        """Output for end-sequence step self.eop: diff SE0, SE0, J; single J."""
        if self.diff and self.eop < 3:
            self.tse0 = 1
        else:
            self.tse0 = 0
            self.tv = self.idle_level

    def _bit(self, d):
        """Destuff and deliver one received bit (13.4)."""
        if self.stuff_en and self.rrun == self.stuff_n:
            exp = 1 - self.rlast if self.stuff_equal else 0
            if d != exp:
                self.stuff_err = 1
            self.rrun, self.rlast = self.count(d, self.rrun, self.rlast)
            return
        self.rrun, self.rlast = self.count(d, self.rrun, self.rlast)
        if self.rstate == HUNT:
            self.hist = (d << 15) | (self.hist >> 1)
            if (self.hist & self.smask) == (self.sync & self.smask):
                self.rstate = ACTIVE
        elif self.rstate == ACTIVE:
            pos = self.rxn - self.take
            if pos < 16:
                self.rxb_new_bits.append((pos, d))
                self.rx_added += 1
            else:
                self.overrun = 1

    def _rx_cycle(self, pins, driving):
        self.rxb_new_bits = []
        self.rx_added = 0
        if self.diff:
            p = self.tx_pin
            level = pins.value(p)
            se0 = int(not level and not pins.value((p + 1) % 24))
        else:
            level = pins.value(self.rx_pin)
            se0 = 0
        listening = self.rstate in (HUNT, ACTIVE) and not (self.diff and driving)
        if self.rstate in (HUNT, ACTIVE) and self.diff and driving:
            self.seen = 0
        edge = level != self.lq and not se0
        self.lq = level
        if not listening:
            return
        P = self.bitp
        H = P >> 1
        if not self.seen:
            if edge and level != self.idle_level:
                self.seen = 1
                self.racc = 0
                self.pl = self.idle_level
                self.rrun = 0
                if self.smask == 0:
                    self.rstate = ACTIVE
                if self.coding == MANCH:
                    self._bit(level ^ self.inv)
        elif self.coding == MANCH:
            a = self.racc + 16
            if edge and self.racc >= (3 * P) >> 2:
                self._bit(level ^ self.inv)
                self.racc = 0
            elif a >= P + H:
                self.rstate = ENDED
            else:
                self.racc = a
        else:
            if edge:
                self.racc = 0
            else:
                a = self.racc + 16
                if self.racc < H <= a:
                    if self.diff and se0:
                        self.rstate = ENDED
                    else:
                        d = int(level == self.pl) if self.coding == NRZI else level
                        self.pl = level
                        self._bit(d ^ self.inv)
                self.racc = a - P if a >= P else a

    def _apply_engine(self):
        # received bits: the engine's take and the codec's new bit, both from start state
        if self.take:
            self.rxb >>= self.take
            self.rxn -= self.take
        for pos, d in self.rxb_new_bits:
            self.rxb |= d << pos
        self.rxn += self.rx_added
        # transmit bits appended above what is left after the codec's take
        for i, b in enumerate(self.put):
            self.txb |= b << (self.txn + i)
        self.txn += len(self.put)
        if self.cmd is not None:
            op, arg = self.cmd
            if op == 0:                                     # hunt
                self.rstate = HUNT
                self.seen = 0
                self.rxn = 0
                self.rxb = 0
                self.hist = 0xFFFF
                self.stuff_err = 0
                self.overrun = 0
            elif op == 1:                                   # rxoff
                self.rstate = OFF
            elif op == 2:                                   # eop
                self.eop_req = 1
            else:                                           # line
                self.sym = arg & 3
