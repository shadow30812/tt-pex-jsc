"""JTAG reference, written from IEEE 1149.1 (the TAP controller state diagram and the scan
rules), not from the firmware: the *target* side, one or more TAPs in a daisy chain.

- On every rising TCK edge a TAP samples TMS and TDI: the state machine moves, and in
  Capture/Shift/Update states the selected register is loaded, shifted (TDI enters at the
  top, the bit at the bottom leaves) or updated.
- On every falling TCK edge TDO changes: in Shift-DR/Shift-IR it is the bottom bit of the
  register being shifted, otherwise TDO is inactive (pulled up here, reads 1).
- Test-Logic-Reset selects IDCODE (or BYPASS on a TAP without one). Five TCKs with TMS = 1
  reach it from any state.

Each TAP here has a 4-bit IR: IDCODE 0b0010, USER 0b1000 (a 16-bit read/write register),
BYPASS 0b1111 and every other code also BYPASS. Capture-IR loads 0b0001 (the standard's
"...01" pattern)."""

TLR, RTI, SEL_DR, CAP_DR, SH_DR, EX1_DR, PAUSE_DR, EX2_DR, UPD_DR, \
    SEL_IR, CAP_IR, SH_IR, EX1_IR, PAUSE_IR, EX2_IR, UPD_IR = range(16)
NAMES = ["Test-Logic-Reset", "Run-Test/Idle", "Select-DR", "Capture-DR", "Shift-DR", "Exit1-DR",
         "Pause-DR", "Exit2-DR", "Update-DR", "Select-IR", "Capture-IR", "Shift-IR", "Exit1-IR",
         "Pause-IR", "Exit2-IR", "Update-IR"]
# next state for TMS = 0, TMS = 1 (IEEE 1149.1 figure 6-1)
NEXT = {TLR: (RTI, TLR), RTI: (RTI, SEL_DR), SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR),
        SH_DR: (SH_DR, EX1_DR), EX1_DR: (PAUSE_DR, UPD_DR), PAUSE_DR: (PAUSE_DR, EX2_DR),
        EX2_DR: (SH_DR, UPD_DR), UPD_DR: (RTI, SEL_DR), SEL_IR: (CAP_IR, TLR),
        CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR), EX1_IR: (PAUSE_IR, UPD_IR),
        PAUSE_IR: (PAUSE_IR, EX2_IR), EX2_IR: (SH_IR, UPD_IR), UPD_IR: (RTI, SEL_DR)}

IR_LEN = 4
IDCODE, USER, BYPASS = 0b0010, 0b1000, 0b1111
USER_LEN = 16


class Tap:
    def __init__(self, idcode):
        assert idcode & 1, "IDCODE bit 0 is always 1"
        self.idcode = idcode
        self.state = TLR
        self.ir = IDCODE
        self.user = 0
        self.sr, self.sr_len = 0, 1
        self.tdo = 1
        self.states = []                       # state after each rising edge, for tests

    def _dr(self):
        if self.ir == IDCODE:
            return self.idcode, 32
        if self.ir == USER:
            return self.user, USER_LEN
        return 0, 1                           # BYPASS: one bit, captures 0

    def rise(self, tms, tdi):
        s = self.state
        if s == CAP_DR:
            self.sr, self.sr_len = self._dr()
        elif s == CAP_IR:
            self.sr, self.sr_len = 0b0001, IR_LEN
        elif s in (SH_DR, SH_IR):
            self.sr = (self.sr >> 1) | (tdi << (self.sr_len - 1))
        elif s == UPD_IR:
            self.ir = self.sr & (2 ** IR_LEN - 1)
        elif s == UPD_DR and self.ir == USER:
            self.user = self.sr & (2 ** USER_LEN - 1)
        self.state = NEXT[s][tms]
        if self.state == TLR:
            self.ir = IDCODE
        self.states.append(self.state)

    def fall(self):
        self.tdo = self.sr & 1 if self.state in (SH_DR, SH_IR) else 1


class Chain:
    """TAPs in a daisy chain: the probe's TDI goes to taps[0], taps[-1]'s TDO back to the
    probe. Feed it the pins every cycle with `step`; it acts on TCK edges."""

    def __init__(self, *idcodes):
        self.taps = [Tap(i) for i in idcodes]
        self.tck = 0
        self.edges = 0

    @property
    def tdo(self):
        return self.taps[-1].tdo

    def step(self, tck, tms, tdi):
        if tck and not self.tck:
            ins = [tdi] + [t.tdo for t in self.taps[:-1]]    # TDOs as they were before the edge
            for t, d in zip(self.taps, ins):
                t.rise(tms, d)
            self.edges += 1
        elif self.tck and not tck:
            for t in self.taps:
                t.fall()
        self.tck = tck
