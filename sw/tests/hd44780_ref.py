"""HD44780 reference, written from the Hitachi HD44780U datasheet, not from the firmware: a
model of the controller on a write-only 4-bit bus (RS, E, D4-D7; R/W grounded), one sample
per microsecond. It latches on E falling, starts in 8-bit mode at power on, follows
"initializing by instruction" for the 4-bit interface (figure 24), executes the instructions
the firmware's users need, and records every timing violation: E high under 450 ns or a cycle
under 1000 ns, RS or data moving in the 195 ns before E falls or the 10 ns after, and a write
while the previous instruction is still executing (37 us; 1.52 ms for clear and home; 4.1 ms
and 100 us after the first two initialisation steps; 15 ms after power on)."""


class HD44780:
    def __init__(self):
        self.ddram = [0x20] * 0x68
        self.addr, self.inc = 0, 1
        self.display = False
        self.four_bit = False            # power on: 8-bit interface
        self.lines = 1
        self.half = None                 # first nibble of a 4-bit transfer
        self.init_steps = 0              # function sets seen in 8-bit mode
        self.busy_until = 15000          # power on: 15 ms with Vcc above 4.5 V
        self.t = 0
        self.prev = None                 # (rs, data, e) at the last sample
        self.e_rise = self.last_rise = None
        self.stable_since = 0
        self.errors, self.log = [], []

    def step(self, rs, d, e):
        """One sample: RS, D7-D4 as a 4-bit number, E."""
        t, p = self.t, self.prev
        if p is not None:
            if (rs, d) != (p[0], p[1]):
                if p[2] == 0 and self.e_fall_t is not None and t - self.e_fall_t < 1:
                    self.errors.append(f"t={t}: data moved within 10 ns of E falling")
                if e:
                    self.errors.append(f"t={t}: data moved while E was high")
                self.stable_since = t
            if e and not p[2]:                                   # E rises
                if self.last_rise is not None and t - self.last_rise < 1:
                    self.errors.append(f"t={t}: E cycle under 1000 ns")
                self.e_rise = self.last_rise = t
            if not e and p[2]:                                   # E falls: latch
                if t - self.e_rise < 1:
                    self.errors.append(f"t={t}: E high under 450 ns")
                if t - self.stable_since < 1:
                    self.errors.append(f"t={t}: data not set up 195 ns before E fell")
                self.e_fall_t = t
                self.latch(rs, d)
        else:
            self.e_fall_t = None
        self.prev = (rs, d, e)
        self.t += 1

    def latch(self, rs, d):
        if not self.four_bit:
            self.execute(rs, d << 4)                             # D3-D0 not wired: read as 0
        elif self.half is None:
            self.half = (rs, d)
        else:
            r0, hi = self.half
            self.half = None
            if r0 != rs:
                self.errors.append(f"t={self.t}: RS changed between the two nibbles")
            self.execute(rs, hi << 4 | d)

    def execute(self, rs, b):
        if self.t < self.busy_until:
            self.errors.append(f"t={self.t}: write while busy ({self.busy_until - self.t} us early)")
        self.log.append((rs, b))
        busy = 37
        if rs:
            self.ddram[self.addr] = b
            self.addr = (self.addr + self.inc) % 0x68
        elif b & 0x80:
            self.addr = b & 0x7F
        elif b & 0x40:
            pass                                                 # CGRAM address: not modelled
        elif b & 0x20:                                           # function set
            if not self.four_bit:
                self.init_steps += 1
                busy = {1: 4100, 2: 100}.get(self.init_steps, 37)
                if not b & 0x10:
                    if self.init_steps < 4:
                        self.errors.append("4-bit mode chosen before three 8-bit function sets")
                    self.four_bit = True
            else:
                self.lines = 2 if b & 0x08 else 1
        elif b & 0x10:
            pass                                                 # cursor/display shift
        elif b & 0x08:
            self.display = bool(b & 0x04)
        elif b & 0x04:
            self.inc = 1 if b & 0x02 else -1
        elif b & 0x02:
            self.addr, busy = 0, 1520
        elif b & 0x01:
            self.ddram, self.addr, self.inc, busy = [0x20] * 0x68, 0, 1, 1520
        self.busy_until = self.t + busy

    def text(self, line, n=16):
        base = 0x40 * line
        return bytes(self.ddram[base:base + n]).decode("ascii")


def word(b, rs=0, long=False):
    """Firmware TX word for byte b."""
    return (b >> 4) | rs << 4 | (b & 15) << 5 | rs << 9 | long << 11


def nibble(n, long=False):
    return n | 1 << 10 | long << 11


# HD44780U figure 24: 4-bit initialisation by instruction (the host waits 15 ms after power on)
INIT = [nibble(3, long=True), nibble(3, long=True), nibble(3), nibble(2),
        word(0x28),             # function set: 4-bit, 2 lines, 5x8 font
        word(0x08),             # display off
        word(0x01, long=True),  # clear
        word(0x06),             # entry mode: increment, no shift
        word(0x0C)]             # display on, cursor off


def text(s, line=0):
    return [word(0x80 | 0x40 * line)] + [word(ord(ch), rs=1) for ch in s]
