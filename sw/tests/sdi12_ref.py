"""SDI-12 reference, written from the SDI-12 specification (version 1.4), not from the
firmware: a sensor on the data line, one sample per cycle with `p` cycles per bit (1200 baud).

Line levels as on the wire: 1 = high voltage = spacing (a 0 bit), 0 = low = marking (a 1 bit,
and the idle state, held by the receivers' pull-downs when nobody drives). Characters are a
start bit (spacing), 7 data bits LSB first, even parity and a stop bit (marking).

The sensor wakes on a break (spacing for at least 12 ms), needs at least 8.33 ms of marking
before the first character of a command, and answers commands addressed to it, ending in
'!': "a!" acknowledge, "aI!" identification, "aM!" start measurement, "aD0!" send data,
"?!" address query; a command for another address sends it back to standby
(it waits for the next break). It starts its answer 8.33 to 15 ms after the stop bit of the '!' (the
recorder must have let go of the line by then: 7.5 ms), with up to 1.66 ms of marking between
characters, and records every violation it sees."""

import random

IDENT = "13PEXTEST SENSOR0011234"


def parity(c):
    return bin(c).count("1") & 1          # even parity bit


def char_bits(c):
    """Line levels of one character, one entry per bit."""
    bits = [0] + [(c >> i) & 1 for i in range(7)] + [parity(c), 1]
    return [1 - b for b in bits]          # negative logic


def wave(s, p, gaps=None):
    """Line samples for a string, `gaps` = marking bits before each character."""
    out = []
    for k, ch in enumerate(s):
        out += [0] * int(round((gaps[k] if gaps else 0) * p))
        n0 = len(out)
        for i, lv in enumerate(char_bits(ord(ch))):
            out += [lv] * (int(round((i + 1) * p)) - int(round(i * p)))
        assert len(out) - n0 == int(round(10 * p))
    return out


class Sensor:
    def __init__(self, p, addr="0", rnd=None, values="+1.23-4.56"):
        self.p, self.addr, self.values = p, addr, values
        self.ms = 1.2 * p                  # cycles per millisecond
        self.rnd = rnd or random.Random(0)
        self.t = 0
        self.high_run = self.low_run = self.prev_low = 0
        self.after_break = False
        self.maybe_break = None
        self.awake = False
        self.start = None                  # cycle of the current start bit's edge
        self.levels = []
        self.cmd = ""
        self.cmd_start = True              # next character starts a command
        self.tx = []                       # our answer, queued line levels
        self.answer_at = None
        self.last_stop = None              # cycle the last command's stop bit ended
        self.errors, self.commands, self.answers = [], [], []

    @property
    def drive(self):
        """Level the sensor drives now, or None (released)."""
        return self.tx[0] if self.tx and self.t >= self.answer_at else None

    def step(self, line, chip_drives):
        """One cycle: the line as everyone sees it, and whether the recorder drives it."""
        t, p = self.t, self.p
        if self.drive is not None:
            if chip_drives:
                self.errors.append(f"t={t}: recorder drives the line during the answer")
            self.tx.pop(0)
            self.t += 1
            return
        if self.answer_at is not None and t >= self.answer_at and not self.tx:
            self.answer_at = None
        if line:
            if self.high_run == 0:
                self.prev_low, self.low_run = self.low_run, 0
            self.high_run += 1
            if self.high_run == int(12 * self.ms):           # a break: wake up, start over
                self.awake, self.after_break, self.start = True, True, None
                self.maybe_break = None
                self.cmd, self.cmd_start = "", True
        else:
            if self.maybe_break:
                tb, c = self.maybe_break
                self.errors.append(f"t={tb}: framing error on {chr(c)!r}")
            self.maybe_break = None
            self.high_run = 0
            self.low_run += 1
        if self.start is None:
            if line and self.high_run == 1 and self.awake and self.answer_at is None:
                self.start, self.levels, self.marking_before = t, [], self.prev_low
        else:
            k = len(self.levels)
            if t >= self.start + (k + 0.5) * p:
                self.levels.append(line)
                if k == 0 and not line:
                    self.start = None                         # a glitch, not a start bit
                elif k == 9:
                    self.char(t)
        self.t += 1

    def char(self, t):
        lv = self.levels
        self.start = None
        bits = [1 - x for x in lv]
        c = sum(bits[1 + i] << i for i in range(7))
        if bits[8] != parity(c):
            self.errors.append(f"t={t}: parity error on {chr(c)!r}")
        if bits[9] != 1:                  # spacing in the stop bit: a break, or an error
            self.maybe_break = (t, c)
            return
        if self.cmd_start and self.after_break:
            if self.marking_before < 8.33 * self.ms:
                self.errors.append(f"t={t}: only {self.marking_before / self.ms:.2f} ms "
                                   "of marking after the break")
            self.after_break = False
        self.cmd_start = False
        self.cmd += chr(c)
        if c == ord("!"):
            self.commands.append(self.cmd)
            self.respond(self.cmd, t + 0.5 * self.p)
            self.cmd, self.cmd_start = "", True

    def respond(self, cmd, stop_end):
        a = self.addr
        if cmd == "?!" or cmd == a + "!":
            ans = a
        elif cmd == a + "I!":
            ans = a + IDENT
        elif cmd == a + "M!":
            ans = a + "0012"                               # 1 s, 2 values
        elif cmd == a + "D0!":
            ans = a + self.values
        else:
            self.awake = False                             # not for us: back to standby,
            return                                         # wake again on the next break
        ans += "\r\n"
        self.answers.append(ans)
        gaps = [0] + [self.rnd.uniform(0, 1.66 * 1.2) for _ in ans[1:]]
        self.tx = wave(ans, self.p, gaps)
        self.answer_at = int(stop_end + self.rnd.uniform(8.34, 15) * self.ms)


def words(cmd, brk=True):
    """Firmware TX words for one command."""
    out = []
    for k, ch in enumerate(cmd):
        c = ord(ch) | parity(ord(ch)) << 7
        out.append((brk and k == 0) | (k == len(cmd) - 1) << 1 | c << 2)
    return out


def answer(rx):
    """Host side: RX words -> (text, parity ok) up to the end marker."""
    s, ok = "", True
    for w in rx:
        if w == 0:
            break
        c = (w >> 8) & 0x7F
        ok &= (w >> 15) == parity(c) and (w & 0xFF) == 0xFF
        s += chr(c)
    return s, ok
