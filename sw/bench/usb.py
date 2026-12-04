"""USB low-speed reference host and cable for the model tests and playground.

Packet and line encoding follow USB 2.0 chapters 7 and 8. The cable wraps a
configured pexsim chip, with the CPU servicing FIFOs through model registers.
"""
from pexsim import regs as R

DP, DM = 0, 1
SYNC = 0x80
USB_CTRL = 0x015B
VERDICT = 19
MARK = 0xFFFF
PID = dict(OUT=0xE1, IN=0x69, SETUP=0x2D, DATA0=0xC3, DATA1=0x4B, ACK=0xD2, NAK=0x5A)


def turnaround_source(source, ticks=60):
    """Use timer reload 0 so the demo can vary the wait beyond the immediate field."""
    timer = "tmr   start 60"
    assert source.count(timer) == source.count(".wrap_target") == 1
    return (source.replace(".wrap_target", f".config tmr_reload0={ticks}\n.wrap_target")
            .replace(timer, "tmr   reload0"))


def bitp(cycles):
    return round(cycles * 16)


def usb_bits(data):
    """Bits on the wire after stuffing (USB 2.0 7.1.9): LSB first, a 0 after six 1s."""
    out, ones = [], 0
    for byte in data:
        for i in range(8):
            b = (byte >> i) & 1
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                out.append(0)
                ones = 0
    return out


def usb_symbols(data, stuff=True):
    """Line symbols ('J', 'K', '0' for SE0) of a packet, including SYNC and EOP (7.1.7)."""
    bits = usb_bits(data) if stuff else [(byte >> i) & 1 for byte in data for i in range(8)]
    level, syms = "J", []
    for b in bits:
        if b == 0:                                   # NRZI: 0 = change, 1 = no change
            level = "K" if level == "J" else "J"
        syms.append(level)
    return syms + ["0", "0", "J"]


LS = {"J": (0, 1), "K": (1, 0), "0": (0, 0)}         # low-speed: J is D- high


def usb_wave(syms, period, start=0.0):
    """Per-cycle (D+, D-) for symbols of `period` cycles (may be fractional)."""
    n = int(start + len(syms) * period) + 1
    wave = [LS["J"]] * n
    for k, s in enumerate(syms):
        for t in range(int(start + k * period), int(start + (k + 1) * period)):
            wave[t] = LS[s]
    return wave


def usb_decode(wave, period):
    """Decode the first packet in a per-cycle (D+, D-) waveform -> (bytes, eop seen)."""
    t0 = next(i for i, s in enumerate(wave) if s == LS["K"])
    bits, prev, ones, k = [], "J", 0, 0
    while True:
        t = int(t0 + (k + 0.5) * period)
        if t >= len(wave):
            return None, False
        s = wave[t]
        if s == (0, 0):
            eop = all(wave[int(t0 + (k + j + 0.5) * period)] == LS[c]
                      for j, c in ((1, "0"), (2, "J")))
            break
        level = "J" if s == LS["J"] else "K"
        b = int(level == prev)
        prev = level
        k += 1
        if ones == 6:                                # stuffed bit: must be 0, dropped
            assert b == 0, "stuff bit missing"
            ones = 0
            continue
        ones = ones + 1 if b else 0
        bits.append(b)
    assert len(bits) % 8 == 0, f"{len(bits)} bits is not whole bytes"
    data = bytes(sum(bits[8 * j + i] << i for i in range(8)) for j in range(len(bits) // 8))
    return data, eop


def crc5(value, nbits=11):
    """CRC-5 of a token's address and endpoint fields, LSB first (8.3.5.1)."""
    reg = 0x1F
    for i in range(nbits):
        if (reg ^ (value >> i)) & 1:
            reg = (reg >> 1) ^ 0x14          # x^5 + x^2 + 1, reflected
        else:
            reg >>= 1
    return reg ^ 0x1F


def crc16(data):
    """CRC-16 of a data field (8.3.5.2): x^16 + x^15 + x^2 + 1, reflected, inverted."""
    reg = 0xFFFF
    for b in data:
        reg ^= b
        for _ in range(8):
            reg = (reg >> 1) ^ 0xA001 if reg & 1 else reg >> 1
    return reg ^ 0xFFFF


def token(pid, addr=0, endp=0):
    v = addr | endp << 7
    v |= crc5(v) << 11
    return bytes([PID[pid], v & 0xFF, v >> 8])


def data_packet(pid, payload, corrupt=False):
    c = crc16(payload) ^ (1 if corrupt else 0)
    return bytes([PID[pid]]) + bytes(payload) + bytes([c & 0xFF, c >> 8])


class UsbCable:
    """The chip on a USB cable to the reference host; the host-side CPU is the test itself,
    with direct register access (the chip test does the same over SPI)."""

    def __init__(self, chip, dev_period, host_period=None, limit=200_000):
        self.period = host_period or dev_period      # host bit time, in cycles
        self.dev_period = dev_period
        self.c, self.t, self.limit = chip, 0, limit
        self.out = None
        self.bus = []                                 # (D+, D-) on the cable, every cycle
        self.drivers = []                             # source of the cable level each cycle
        self.host = []                                # host drive queue, None = released
        self.rx = []                                  # words the host CPU read from engine 0
        self.feed = []                                # words the host CPU puts in engine 1's TX

    def step(self):
        if self.t >= self.limit:
            raise ValueError(f"USB exchange exceeded {self.limit} cycles")
        c = self.c
        if self.feed and len(c.engines[1].tx) < 4:
            c.write_reg(R.eng(1, "TXFIFO"), self.feed.pop(0))
        drive = self.host.pop(0) if self.host else None
        o = self.out
        dev = o is not None and (o["uio_oe"] >> DP) & 1
        assert not (drive and dev), f"cycle {self.t}: host and device both drive the cable"
        if drive:
            bus = drive
            origin = "USB host"
        elif dev:
            bus = ((o["uio_out"] >> DP) & 1, (o["uio_out"] >> DM) & 1)
            origin = "engine 1 codec"
        else:
            bus = LS["J"]
            origin = "pull-up"
        self.out = c.step(0, bus[0] << DP | bus[1] << DM)
        self.bus.append(bus)
        self.drivers.append(origin)
        while c.engines[0].rx.q:
            self.rx.append(c.read_reg(R.eng(0, "RXFIFO")))
        assert not c.engines[0].trapped and not c.engines[1].trapped
        self.t += 1

    def idle(self, bits):
        for _ in range(int(bits * self.period)):
            self.step()

    def send(self, pkt):
        """Host sends one packet; returns the cycle at which its EOP's J begins."""
        syms = usb_symbols(bytes([SYNC]) + pkt)
        wave = usb_wave(syms, self.period)
        end = self.t + int((len(syms) - 1) * self.period)
        self.host = [s if i < end - self.t else None for i, s in enumerate(wave)]
        while self.host:
            self.step()
        return end

    def reply(self, end, bits=16):
        """What the device sends within `bits` bit times after the host's EOP:
        (packet bytes without SYNC, turnaround in bit times) or (None, None)."""
        while self.t < end + bits * self.period:
            self.step()
        seg = self.bus[end:]
        k = next((i for i, s in enumerate(seg) if s == LS["K"]), None)
        if k is None:
            return None, None
        quiet = 0
        while quiet < 2 * self.period:                 # let a long packet finish
            self.step()
            quiet = 0 if (self.out["uio_oe"] >> DP) & 1 else quiet + 1
        data, eop = usb_decode(self.bus[end:], self.dev_period)   # the device's bit rate
        assert eop and data[0] == SYNC, "device packet without SYNC or EOP"
        return data[1:], k / self.period

    def host_rx_packets(self):
        """Engine 0's output stream split at the end markers: [(PID, bytes)]."""
        pkts, cur = [], []
        for w in self.rx:
            if w == MARK:
                pkts.append((cur[0] >> 8, bytes(cur[1:])))
                cur = []
            else:
                cur.append(w)
        return pkts

    def load_reply(self, pkt):
        """Host CPU queues a packet for the next IN: header word, then two bytes per word."""
        body = pkt[1:]
        words = [pkt[0] | (len(body) - 1) << 8]
        for i in range(0, len(body), 2):
            words.append(body[i] | (body[i + 1] << 8 if i + 1 < len(body) else 0))
        self.feed += words


def turnaround_ok(ta):
    return 2.0 <= ta <= 7.5                            # USB 2.0 7.1.18.1, low speed


GET_DESCRIPTOR = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]   # device descriptor, 18 bytes
DEVICE_DESC = bytes([0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08])  # first 8 bytes
