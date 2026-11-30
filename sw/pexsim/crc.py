"""Per-engine serial CRC unit (isa.md section 11)."""

from collections import deque

QUEUE_BITS = 16

# preset -> (W, POLY, init_ones, refout, xor_ones, RESID)   (isa.md section 11 table)
PRESETS = {
    0: (5, 0x05, 1, 1, 1, 0x0C),          # CRC-5/USB      INIT 0x1F, XOROUT 0x1F
    1: (16, 0x8005, 1, 1, 1, 0x800D),     # CRC-16/USB     INIT 0xFFFF, XOROUT 0xFFFF
    2: (16, 0x1021, 1, 0, 0, 0x0000),     # CRC-16/CCITT-FALSE
    3: (15, 0x4599, 0, 0, 0, 0x0000),     # CRC-15/CAN
    4: (8, 0x07, 0, 0, 0, 0x00),          # CRC-8/SMBus
    5: (1, 0x1, 0, 0, 0, 0x0),            # parity
}


def bitrev(v, w):
    r = 0
    for i in range(w):
        r |= ((v >> i) & 1) << (w - 1 - i)
    return r


class CrcUnit:
    def __init__(self):
        # Reset values from regs.yaml: width_m1 = 15, POLY = 0x1021, everything else 0.
        self.width_m1 = 15
        self.refout = 0
        self.init_ones = 0
        self.xor_ones = 0
        self.poly = 0x1021
        self.resid = 0
        self.R = 0                      # spec_questions Q17: R resets to 0
        self.queue = deque()            # bits waiting to be consumed, line order
        self.pending = []               # bits queued this cycle (enter the queue at the edge)
        self.qlen0 = 0                  # queue length at the start of the current cycle

    @property
    def W(self):
        return self.width_m1 + 1

    @property
    def mask(self):
        return (1 << self.W) - 1

    # --- host view -------------------------------------------------------------------
    @property
    def cfg(self):
        return self.width_m1 | self.refout << 5 | self.init_ones << 6 | self.xor_ones << 7

    @cfg.setter
    def cfg(self, v):
        self.width_m1 = v & 31
        self.refout = (v >> 5) & 1
        self.init_ones = (v >> 6) & 1
        self.xor_ones = (v >> 7) & 1

    def result(self):
        # bits of R at or above W are not part of the CRC (isa.md 11): a width change
        # without `crc init` leaves them in R, but result and check ignore them
        r = bitrev(self.R & self.mask, self.W) if self.refout else self.R & self.mask
        if self.xor_ones:
            r ^= self.mask
        return r & 0xFFFF

    # --- engine view (start-of-cycle state) ------------------------------------------
    def begin_cycle(self):
        self.qlen0 = len(self.queue)

    def room(self):
        return QUEUE_BITS - self.qlen0

    def busy(self):
        return self.qlen0 != 0

    def enqueue(self, bits):
        self.pending.extend(bits)

    def init(self):
        self.R = self.mask if self.init_ones else 0

    def preset(self, p):
        if p not in PRESETS:            # 6, 7: custom, keep CRC_CFG / CRC_POLY (Q16)
            return
        w, poly, init_ones, refout, xor_ones, resid = PRESETS[p]
        self.width_m1 = w - 1
        self.poly, self.init_ones, self.refout, self.xor_ones, self.resid = (
            poly, init_ones, refout, xor_ones, resid)

    def check(self):
        return (self.R & self.mask) == (self.resid & self.mask)

    # --- clock edge: consume one bit present at the start of the cycle ---------------
    def clock(self):
        if self.queue:
            bit = self.queue.popleft()
            fb = ((self.R >> (self.W - 1)) & 1) ^ bit
            self.R = (self.R << 1) & self.mask
            if fb:
                self.R ^= self.poly & self.mask
        self.queue.extend(self.pending)
        self.pending = []


def reference_crc(data_bits, preset):
    """Pure-function CRC of a list of line-order bits using a preset (for tests/tools)."""
    u = CrcUnit()
    u.preset(preset)
    u.init()
    for b in data_bits:
        u.queue.append(b)
        u.clock()
    return u
