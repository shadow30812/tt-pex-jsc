"""One PEX engine: architectural state (isa.md section 2) and instruction semantics (4, 5)."""

from collections import deque

from .codec import Codec, OFF, ENDED
from .crc import CrcUnit

M16 = 0xFFFF


class Trap(Exception):
    """Raised by decode for a reserved / unsupported encoding."""


def nfield(v):
    """`n` fields encode 1-16 with 0 meaning 16 (isa.md section 1)."""
    v &= 15
    return 16 if v == 0 else v


def bitrev16(v):
    return int(f"{v & M16:016b}"[::-1], 2)


def bits_line_order(value, n, lsb_first):
    if lsb_first:
        return [(value >> i) & 1 for i in range(n)]
    return [(value >> i) & 1 for i in range(n - 1, -1, -1)]


class Fifo:
    """FIFO with start-of-cycle full/empty view for engines; engine pushes land at the edge."""

    def __init__(self, depth):
        self.depth = depth
        self.q = deque()
        self.pending = []
        self.snap = 0

    def begin_cycle(self):
        self.snap = len(self.q)

    def full(self):
        return self.snap >= self.depth

    def empty(self):
        return self.snap == 0

    def push(self, v):
        self.pending.append(v & M16)

    def pop(self):
        return self.q.popleft()

    def commit(self):
        self.q.extend(self.pending)
        self.pending = []

    def host_push(self, v):
        if len(self.q) >= self.depth:
            return False
        self.q.append(v & M16)
        return True

    def host_pop(self):
        return self.q.popleft() if self.q else 0

    def contents(self):
        return list(self.q)

    def __len__(self):
        return len(self.q)


class Engine:
    def __init__(self, chip, idx, imem_depth, fifo_depth, has_codec=False, has_crc=True):
        self.chip = chip
        self.idx = idx
        self.imem_depth = imem_depth
        self.pc_bits = imem_depth.bit_length() - 1
        self.imem = [0] * imem_depth          # IMEM is "undefined" at reset; model uses 0
        self.tx = Fifo(fifo_depth)
        self.rx = Fifo(fifo_depth)
        self.crc = CrcUnit()                  # idle (never fed) when has_crc is False
        self.has_crc = has_crc
        self.codec = Codec() if has_codec else None
        # host configuration registers
        self.clkdiv_int = 1
        self.clkdiv_frac = 0
        self.wrap_top = 63 & (imem_depth - 1)
        self.wrap_bottom = 0
        self.execctrl = 0
        self.shiftctrl = 0
        self.pinctrl0 = 0
        self.pinctrl1 = 0
        self.tmr_reload = [0, 0]
        self.tmr_prescale = 0
        # debug
        self.dbg_halt = 1
        self.bp_en = 0
        self.bp_addr = 0
        self.stepping = False
        self.step_need_retire = False
        self.bp_skip = False
        self.st_bkpt = 0
        self.st_trap = 0
        # architectural state
        self.pc = 0
        self.x = self.y = 0
        self.isr = 0
        self.isr_cnt = 0
        self.osr = 0
        self.osr_cnt = 16
        self.flag = 0
        self.delay = 0
        self.pin_out = 0
        self.pin_dir = 0
        self.snap = 0
        self.attempted = False                # current instruction already attempted once
        # timer
        self.t_count = 0
        self.t_running = 0
        self.t_expired = 0
        self.t_pcnt = 0
        self.t_pulse = False
        self.t_running0 = self.t_expired0 = 0
        # divider
        self.div_cnt = 0
        self.div_acc = 0
        # barrier
        self.arrival = False
        self.sync_mask = 0
        self.sync_released = False

    # ------------------------------------------------------------------ config fields
    def f(self, reg, lsb, width):
        return (reg >> lsb) & ((1 << width) - 1)

    @property
    def ss_count(self):
        return min(self.f(self.execctrl, 0, 3), 4)       # Q7: 5-7 behave as 4

    ss_opt = property(lambda s: s.f(s.execctrl, 3, 1))
    ss_pindirs = property(lambda s: s.f(s.execctrl, 4, 1))
    jmp_pin = property(lambda s: s.f(s.execctrl, 5, 5))
    push_thresh = property(lambda s: nfield(s.shiftctrl))
    pull_thresh = property(lambda s: nfield(s.shiftctrl >> 4))
    autopush = property(lambda s: s.f(s.shiftctrl, 8, 1))
    autopull = property(lambda s: s.f(s.shiftctrl, 9, 1))
    in_right = property(lambda s: s.f(s.shiftctrl, 10, 1))
    out_right = property(lambda s: s.f(s.shiftctrl, 11, 1))
    chain_out = property(lambda s: s.f(s.shiftctrl, 14, 1))
    in_base = property(lambda s: s.f(s.pinctrl0, 0, 5))
    out_base = property(lambda s: s.f(s.pinctrl0, 5, 5))
    out_count = property(lambda s: min(s.f(s.pinctrl0, 10, 5), 16))
    set_base = property(lambda s: s.f(s.pinctrl1, 0, 5))
    set_count = property(lambda s: min(s.f(s.pinctrl1, 5, 3), 5))
    ss_base = property(lambda s: s.f(s.pinctrl1, 8, 5))

    # ------------------------------------------------------------------ run control
    @property
    def running(self):
        en = (self.chip.ctrl_en >> self.idx) & 1
        return bool(en and (not self.dbg_halt or self.stepping))

    @property
    def halted(self):
        return not self.running

    @property
    def trapped(self):
        return bool(self.st_trap)

    @property
    def txfifo(self):
        return self.tx.contents()

    @property
    def rxfifo(self):
        return self.rx.contents()

    def pins_seen(self):
        """pin_out / pin_dir as the pin subsystem sees them (codec override, isa.md 13.2)."""
        if self.codec:
            return self.codec.override(self.pin_out, self.pin_dir)
        return self.pin_out, self.pin_dir

    def halt_now(self):
        self.dbg_halt = 1
        self.stepping = False
        self.attempted = False                 # blocked instruction re-attempted on resume

    def restart(self):
        self.isr = 0
        self.isr_cnt = 0
        self.osr_cnt = 16
        self.delay = 0
        self.t_running = 0
        self.t_expired = 0
        self.t_count = 0
        self.t_pcnt = 0
        self.div_cnt = self.div_acc = 0
        self.arrival = False
        self.sync_released = False
        self.attempted = False

    def divider(self):
        """Advance the divider one cycle; returns tick (isa.md section 3)."""
        if self.div_cnt == 0:
            s = self.div_acc + self.clkdiv_frac
            self.div_acc = s & 0xFF
            self.div_cnt = (self.clkdiv_int or 1) - 1 + (s >> 8)
            return True
        self.div_cnt -= 1
        return False

    def timer_cycle(self):
        """Snapshot timer state for this cycle, compute the expire pulse, advance (section 7)."""
        self.t_running0, self.t_expired0 = self.t_running, self.t_expired
        self.t_pulse = False
        if self.t_running:
            if self.t_pcnt >= self.tmr_prescale:
                self.t_pcnt = 0
                self.t_count = (self.t_count - 1) & M16
                if self.t_count == 0:
                    self.t_running = 0
                    self.t_expired = 1
                    self.t_pulse = True
            else:
                self.t_pcnt += 1

    # ------------------------------------------------------------------ helpers
    def status_word(self):
        tl = min(self.tx.snap, 7)
        rl = min(self.rx.snap, 7)
        return (tl | rl << 3 | int(self.tx.empty()) << 6 | int(self.rx.full()) << 7
                | self.flag << 8 | self.t_running0 << 9 | self.t_expired0 << 10)

    def in_window(self, n):
        return self.chip.pins.window(self.in_base, n)

    def write_window(self, base, count, value, dirs):
        for i in range(count):
            p = (base + i) % 24
            b = (value >> i) & 1
            if dirs:
                self.pin_dir = (self.pin_dir & ~(1 << p)) | (b << p)
            else:
                self.pin_out = (self.pin_out & ~(1 << p)) | (b << p)

    def push_target(self, chain):
        if chain:
            return self.chip.engines[(self.idx + 1) % self.chip.n_engines].tx
        return self.rx

    def split_ds(self, ds):
        """-> (side-set enable, side value, side width, delay)."""
        sc = self.ss_count
        d = ds & ((1 << (4 - sc)) - 1)
        field = ds >> (4 - sc) if sc else 0
        if sc and self.ss_opt:
            return (field >> (sc - 1)) & 1, field & ((1 << (sc - 1)) - 1), sc - 1, d
        return int(sc > 0), field, sc, d

    # ------------------------------------------------------------------ decode (traps)
    def check_trap(self, w):
        op, a = w >> 12, w & 0xFF
        if op in (0, 1):
            if (a & 63) >> self.pc_bits:
                raise Trap("jump target out of IMEM")
        elif op == 2:
            src, idx = (a >> 5) & 3, a & 31
            nev = 9 if self.codec else 3
            if src in (0, 1) and idx >= 24 or src == 2 and idx >= 8 or src == 3 and idx >= nev:
                raise Trap("wait source")
        elif op == 3:
            if (a >> 5) == 4 and not self.codec:
                raise Trap("codec source")
            if (a >> 4) & 1 and not self.has_crc:
                raise Trap("crc feed without CRC unit")
        elif op == 4:
            if (a >> 5) == 4 and not self.codec:
                raise Trap("codec destination")
            if (a >> 4) & 1 and not self.has_crc:
                raise Trap("crc feed without CRC unit")
        elif op == 5:
            if a & 0x0F or (a >> 7) and (a >> 4) & 1:
                raise Trap("push/pull reserved bits")
        elif op == 6:
            if (a & 7) == 5 and not self.has_crc:
                raise Trap("mov from crc without CRC unit")
        elif op == 7:
            if (a >> 5) >= 5:
                raise Trap("set destination")
        elif op == 0xA:
            if 2 <= (a >> 5) <= 5 and a & 15:
                raise Trap("alu arg must be 0")
        elif op == 0xB:
            cop, arg = a >> 5, a & 31
            if cop >= 4 or cop == 1 and not 1 <= arg <= 16 or not self.has_crc:
                raise Trap("crc op")
        elif op == 0xC:
            if a & 0x18:
                raise Trap("irq reserved bits")
        elif op == 0xE:
            cop, arg = a >> 5, a & 31
            if not self.codec or cop >= 4 or cop < 3 and arg or cop == 3 and arg >> 2:
                raise Trap("codec")
        elif op == 0xF:
            if (a >> 5) >= 5:
                raise Trap("sys op")

    # ------------------------------------------------------------------ one tick
    def tick(self):
        if self.delay > 0:
            self.delay -= 1
            self._step_done_check()
            return
        w = self.imem[self.pc]
        first = not self.attempted
        if first and self.bp_en and self.pc == self.bp_addr and not self.bp_skip:
            self.st_bkpt = 1
            self.bp_skip = True
            self.halt_now()
            return
        try:
            self.check_trap(w)
        except Trap:
            self.st_trap = 1
            self.bp_skip = False
            self.halt_now()
            return
        ds = (w >> 8) & 15
        ss_en, ss_val, ss_w, d = self.split_ds(ds)
        self.attempted = True
        res = self.execute(w >> 12, w & 0xFF, first)
        if first and ss_en:
            # side-set is written after the instruction's own pin writes so that it wins
            self.write_window(self.ss_base, ss_w, ss_val, self.ss_pindirs)
        if res is None:                       # blocked
            return
        jump, halt_after = res
        old_pc = self.pc
        if jump is not None:
            self.pc = jump & (self.imem_depth - 1)
        elif self.pc == self.wrap_top:
            self.pc = self.wrap_bottom & (self.imem_depth - 1)
        else:
            self.pc = (self.pc + 1) % self.imem_depth
        self.delay = d
        self.attempted = False
        self.bp_skip = False
        self.step_need_retire = False
        self.chip.retired.append(dict(
            engine=self.idx, cycle=self.chip.cycle, pc=old_pc, insn=w, x=self.x, y=self.y,
            isr=self.isr, osr=self.osr, isr_cnt=self.isr_cnt, osr_cnt=self.osr_cnt,
            flag=self.flag, next_pc=self.pc))
        if halt_after:
            if halt_after == 2:
                self.st_bkpt = 1
            self.halt_now()
            return
        self._step_done_check()

    def _step_done_check(self):
        if self.stepping and not self.step_need_retire and self.delay == 0:
            self.halt_now()

    # ------------------------------------------------------------------ semantics
    def execute(self, op, a, first):
        """Return None if blocked, else (jump_target or None, halt_after)."""
        chip = self.chip
        NOJ = (None, 0)
        if op == 0x0:                                   # JMP (5.2)
            cc, addr = a >> 6, a & 63
            if cc == 0:
                taken = True
            elif cc == 1:
                taken = self.x == 0
            elif cc == 2:
                taken = self.x != 0
                self.x = (self.x - 1) & M16
            else:
                taken = self.y != 0
                self.y = (self.y - 1) & M16
            return (addr if taken else None, 0)
        if op == 0x1:                                   # JMPF (5.3)
            cc, addr = a >> 6, a & 63
            taken = [self.y == 0, self.x != self.y,
                     chip.pins.value(self.jmp_pin) == 1, self.flag == 1][cc]
            return (addr if taken else None, 0)
        if op == 0x2:                                   # WAIT (5.4)
            pol, src, idx = a >> 7, (a >> 5) & 3, a & 31
            if src == 0:
                cond = chip.pins.value(idx)
            elif src == 1:
                cond = chip.pins.value(self.in_base + idx)
            elif src == 2:
                cond = (chip.irq_snap >> idx) & 1
            else:
                ev = [self.t_expired0, int(self.tx.empty()), int(self.in_window(8) != self.snap)]
                if self.codec:
                    ev += self.codec.events(chip.pins)
                cond = ev[idx]
            if cond == pol:
                self.flag = 0
                return NOJ
            if self.t_pulse:
                self.flag = 1
                return NOJ
            return None
        if op == 0x3:                                   # IN (5.5)
            src, crc, n = a >> 5, (a >> 4) & 1, nfield(a)
            cnt_after = min(16, self.isr_cnt + n)
            need_push = self.autopush and cnt_after >= self.push_thresh
            target = self.push_target(self.chain_out)
            if src == 4 and self.codec.rxn0 < n:        # codec (13.5): not enough bits
                if self.codec.rstate0 in (OFF, ENDED):
                    self.flag = 1
                    return NOJ
                return None
            if need_push and target.full():
                return None
            if crc and self.crc.room() < n:
                return None
            if src == 4:
                bits = self.codec.rx_peek(n)            # oldest first
                self.codec.take = n
                self.flag = 0
                order = bits if self.in_right else bits[::-1]
                val = sum(b << i for i, b in enumerate(order))
            else:
                val = {0: lambda: self.in_window(16), 1: lambda: self.x, 2: lambda: self.y,
                       3: lambda: 0, 5: lambda: chip.tstamp, 6: lambda: self.isr,
                       7: lambda: self.osr}[src]()
            s = val & ((1 << n) - 1)
            if self.in_right:
                self.isr = ((self.isr >> n) | (s << (16 - n))) & M16
            else:
                self.isr = ((self.isr << n) | s) & M16
            self.isr_cnt = cnt_after
            if crc:
                self.crc.enqueue(bits_line_order(s, n, self.in_right))
            if need_push:
                target.push(self.isr)
                self.isr = 0
                self.isr_cnt = 0
            return NOJ
        if op == 0x4:                                   # OUT (5.6)
            dst, crc, n = a >> 5, (a >> 4) & 1, nfield(a)
            refill = self.autopull and self.osr_cnt >= self.pull_thresh
            if refill and self.tx.empty():
                return None
            if crc and self.crc.room() < n:
                return None
            if dst == 4 and self.codec.tx_room() < n:
                return None
            if refill:
                self.osr, self.osr_cnt = self.tx.pop(), 0
            if self.out_right:
                d = self.osr & ((1 << n) - 1)
                self.osr = self.osr >> n
            else:
                d = (self.osr >> (16 - n)) & ((1 << n) - 1)
                self.osr = (self.osr << n) & M16
            self.osr_cnt = min(16, self.osr_cnt + n)
            if crc:
                self.crc.enqueue(bits_line_order(d, n, self.out_right))
            jump = None
            if dst == 0:
                self.write_window(self.out_base, self.out_count, d, False)
            elif dst == 1:
                self.x = d
            elif dst == 2:
                self.y = d
            elif dst == 5:
                self.write_window(self.out_base, self.out_count, d, True)
            elif dst == 6:
                jump = d
            elif dst == 7:
                self.isr, self.isr_cnt = d, n
            elif dst == 4:
                self.codec.put = bits_line_order(d, n, self.out_right)
            return (jump, 0)
        if op == 0x5:                                   # PUSH / PULL (5.7)
            pull, ifc, blk, chain = a >> 7, (a >> 6) & 1, (a >> 5) & 1, (a >> 4) & 1
            if not pull:
                if ifc and self.isr_cnt < self.push_thresh:
                    return NOJ
                target = self.push_target(chain)
                if target.full():
                    if blk:
                        return None
                    self.flag = 1
                    return NOJ
                target.push(self.isr)
                self.isr, self.isr_cnt, self.flag = 0, 0, 0
                return NOJ
            if ifc and self.osr_cnt < self.pull_thresh:
                return NOJ
            if self.tx.empty():
                if blk:
                    return None
                self.flag = 1
                return NOJ
            self.osr, self.osr_cnt, self.flag = self.tx.pop(), 0, 0
            return NOJ
        if op == 0x6:                                   # MOV (5.8)
            dst, mop, src = a >> 5, (a >> 3) & 3, a & 7
            if src == 5 and self.crc.busy():
                return None
            v = [lambda: self.in_window(16), lambda: self.x, lambda: self.y, lambda: 0,
                 self.status_word, self.crc.result, lambda: self.isr, lambda: self.osr][src]()
            v &= M16
            if mop == 1:
                v = ~v & M16
            elif mop == 2:
                v = bitrev16(v)
            elif mop == 3:
                v = ((v & 0xFF) << 8) | (v >> 8)
            jump = None
            if dst == 0:
                self.write_window(self.out_base, self.out_count, v, False)
            elif dst == 1:
                self.x = v
            elif dst == 2:
                self.y = v
            elif dst == 3:
                self.flag = int(v != 0)
            elif dst == 4:
                jump = v
            elif dst == 5:
                self.isr, self.isr_cnt = v, 0
            elif dst == 6:
                self.osr, self.osr_cnt = v, 0
            else:
                self.write_window(self.out_base, self.out_count, v, True)
            return (jump, 0)
        if op == 0x7:                                   # SET (5.9)
            dst, data = a >> 5, a & 31
            if dst == 0:
                self.write_window(self.set_base, self.set_count, data, False)
            elif dst == 1:
                self.x = data
            elif dst == 2:
                self.y = data
            elif dst == 3:
                self.write_window(self.set_base, self.set_count, data, True)
            else:
                self.flag = data & 1
            return NOJ
        if op == 0x8:                                   # LDX (5.10)
            self.x = ((self.x & 0xFF) << 8) | a
            return NOJ
        if op == 0x9:                                   # LDY
            self.y = ((self.y & 0xFF) << 8) | a
            return NOJ
        if op == 0xA:                                   # ALU (5.11)
            aop, r, arg = a >> 5, (a >> 4) & 1, a & 15
            R, other = (self.y, self.x) if r else (self.x, self.y)
            R = [R + arg, R - arg, R + other, R - other, R ^ other, R & other,
                 R << arg, R >> arg][aop] & M16
            if r:
                self.y = R
            else:
                self.x = R
            self.flag = int(R == 0)
            return NOJ
        if op == 0xB:                                   # CRC (5.12)
            cop, arg = a >> 5, a & 31
            if cop == 1:
                if self.crc.room() < arg:
                    return None
                self.crc.enqueue(bits_line_order(self.x, arg, False))
                return NOJ
            if self.crc.busy():
                return None
            if cop == 0:
                self.crc.init()
            elif cop == 2:
                self.flag = int(self.crc.check())
            else:
                self.crc.preset(arg & 7)
            return NOJ
        if op == 0xC:                                   # IRQ (5.13)
            mode, rel, idx = a >> 6, (a >> 5) & 1, a & 7
            if rel:
                idx = ((idx + self.idx) % 4) | (idx & 4)
            bit = 1 << idx
            if mode == 0:
                chip.irq_set |= bit
                return NOJ
            if mode == 1:
                chip.irq_clr |= bit
                return NOJ
            if mode == 2:
                if first:
                    chip.irq_set |= bit
                    return None
                return None if chip.irq_snap & bit else NOJ
            if chip.irq_snap & bit:
                chip.irq_clr |= bit
                return NOJ
            return None
        if op == 0xD:                                   # TMR (5.14)
            top, imm = a >> 6, a & 63
            if top == 3:
                self.t_running = 0
            else:
                v = [self.tmr_reload[0], self.tmr_reload[1], imm][top]
                self.t_count = v
                self.t_expired = int(v == 0)
                self.t_running = int(v != 0)
                self.t_pcnt = 0
            return NOJ
        if op == 0xE:                                   # CODEC (5.15)
            cop, arg = a >> 5, a & 31
            if cop == 2 and self.codec.eop_req0:
                return None
            self.codec.cmd = (cop, arg)
            return NOJ
        if op == 0xF:                                   # SYS (5.16)
            sop, arg = a >> 5, a & 31
            if sop == 1:
                return (None, 1)
            if sop == 2:
                return (None, 2)
            if sop == 3:
                self.snap = self.in_window(8)
            elif sop == 4:
                if self.sync_released:
                    self.sync_released = False
                    return NOJ
                self.arrival = True
                self.sync_mask = arg & 15
                return None
            return NOJ
        raise AssertionError("unreachable: op %x" % op)
