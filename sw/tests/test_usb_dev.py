"""USB low-speed device firmware (sw/firmware/usb_dev.pex + usb_crc.pex) on pexsim, against a
reference USB host.

The chip is the hardened variant: the codec in engine 1 (usb_dev), the CRC unit in engine 0
(usb_crc). The reference host is written from USB 2.0 chapter 8, not from isa.md: tokens with
their CRC-5 (8.3.5.1), data packets with CRC-16 (8.3.5.2), handshakes, and the device's
turnaround of 2 to 7.5 bit times after the end of the host's packet (7.1.18.1). The line
encoding and decoding are the USB references of test_codec.py. Both share D+ = G0 and
D- = G1, with the 1.5 kOhm D- pull-up giving J when nobody drives."""

import pytest

from helpers import firmware, go, install, owner
from pexsim import Chip
from pexsim import regs as R
from test_codec import LS, SYNC, USB_CTRL, bitp, usb_decode, usb_symbols, usb_wave

DP, DM = 0, 1
VERDICT = 19                       # virtual pin: CRC good (usb_crc -> usb_dev)
PID = dict(OUT=0xE1, IN=0x69, SETUP=0x2D, DATA0=0xC3, DATA1=0x4B, ACK=0xD2, NAK=0x5A)
MARK = 0xFFFF


# ------------------------------------------------------------------ USB 2.0 chapter 8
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


def test_reference_crcs():
    """The reference against published values: SETUP to address 0 is 2D 00 10, and the
    CRC-16 check value of "123456789" is 0xB4C8."""
    assert token("SETUP") == bytes([0x2D, 0x00, 0x10])
    assert crc16(b"123456789") == 0xB4C8


# ------------------------------------------------------------------ bench
class Bench:
    """The chip on a USB cable to the reference host; the host-side CPU is the test itself,
    with direct register access (the chip test does the same over SPI)."""

    def __init__(self, dev_period=26.6875, host_period=None):
        self.period = host_period or dev_period      # the host's bit time, in cycles
        self.dev_period = dev_period
        c = Chip(n_engines=2, imem_depth=64, fifo_depth=4, has_codec=[False, True],
                 has_crc=[True, False])
        install(c, 0, firmware("usb_crc"), start=False, CLKDIV_INT=1)
        install(c, 1, firmware("usb_dev"), start=False, CLKDIV_INT=1, CDC_CTRL=USB_CTRL,
                CDC_BITP=bitp(dev_period), CDC_PINS=DP, CDC_SYNC=0x8000, CDC_SMASK=0xFF00)
        assert USB_CTRL == 0x015B                     # isa.md 13.7
        owner(c, DP, 3)
        owner(c, DM, 3)
        owner(c, VERDICT, 2)
        go(c, 0)
        go(c, 1)
        self.c, self.t = c, 0
        self.out = None
        self.bus = []                                 # (D+, D-) on the cable, every cycle
        self.host = []                                # host drive queue, None = released
        self.rx = []                                  # words the host CPU read from engine 0
        self.feed = []                                # words the host CPU puts in engine 1's TX

    def step(self):
        c = self.c
        if self.feed and len(c.engines[1].tx) < 4:
            c.write_reg(R.eng(1, "TXFIFO"), self.feed.pop(0))
        drive = self.host.pop(0) if self.host else None
        o = self.out
        dev = o is not None and (o["uio_oe"] >> DP) & 1
        assert not (drive and dev), f"cycle {self.t}: host and device both drive the cable"
        if drive:
            bus = drive
        elif dev:
            bus = ((o["uio_out"] >> DP) & 1, (o["uio_out"] >> DM) & 1)
        else:
            bus = LS["J"]
        self.out = c.step(0, bus[0] << DP | bus[1] << DM)
        self.bus.append(bus)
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


# ------------------------------------------------------------------ tests
GET_DESCRIPTOR = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x12, 0x00]   # device descriptor, 18 bytes
DEVICE_DESC = bytes([0x12, 0x01, 0x10, 0x01, 0x00, 0x00, 0x00, 0x08])  # first 8 bytes


@pytest.mark.parametrize("dev_mhz", [36, 40])
def test_control_read_setup_in_status(dev_mhz):
    """A control read as a USB host does it while enumerating: SETUP + DATA0 -> ACK; IN before
    the host CPU has the answer -> NAK; IN -> DATA1 with the descriptor, host ACKs; OUT +
    zero-length DATA1 status -> ACK. Every answer comes 2 to 7.5 bit times after the host's
    end of packet, and the host CPU sees every packet with its end marker."""
    b = Bench(dev_period=(24 if dev_mhz == 36 else 26.6875))
    b.idle(20)
    assert b.reply(b.send(token("SETUP")))[0] is None          # tokens get no answer
    pkt, ta = b.reply(b.send(data_packet("DATA0", GET_DESCRIPTOR)))
    assert pkt == bytes([PID["ACK"]]) and turnaround_ok(ta), (pkt, ta)
    pkt, ta = b.reply(b.send(token("IN")))
    assert pkt == bytes([PID["NAK"]]) and turnaround_ok(ta), (pkt, ta)
    answer = data_packet("DATA1", DEVICE_DESC)
    b.load_reply(answer)
    b.idle(10)
    pkt, ta = b.reply(b.send(token("IN")))
    assert pkt == answer and turnaround_ok(ta), (pkt.hex() if pkt else pkt, ta)
    assert crc16(pkt[1:-2]) == pkt[-2] | pkt[-1] << 8
    assert b.reply(b.send(bytes([PID["ACK"]])))[0] is None     # handshakes get no answer
    assert b.reply(b.send(token("OUT")))[0] is None
    pkt, ta = b.reply(b.send(data_packet("DATA1", [])))
    assert pkt == bytes([PID["ACK"]]) and turnaround_ok(ta)
    b.idle(20)
    got = b.host_rx_packets()
    want = [token("SETUP"), data_packet("DATA0", GET_DESCRIPTOR), token("IN"), token("IN"),
            bytes([PID["ACK"]]), token("OUT"), data_packet("DATA1", [])]
    assert [(p, d) for p, d in got] == [(w[0], w[1:]) for w in want]


def test_bad_crc_gets_no_answer():
    """A DATA packet with a CRC error must not be acknowledged (8.6.4: the host times out and
    retries); the retry with a good CRC is."""
    b = Bench()
    b.idle(20)
    b.send(token("OUT"))
    assert b.reply(b.send(data_packet("DATA0", [1, 2, 3, 4], corrupt=True)))[0] is None
    b.send(token("OUT"))
    pkt, ta = b.reply(b.send(data_packet("DATA0", [1, 2, 3, 4])))
    assert pkt == bytes([PID["ACK"]]) and turnaround_ok(ta)


@pytest.mark.parametrize("skew", [-0.015, 0.015])
def test_host_clock_tolerance(skew):
    """The host's bit rate may be off by 1.5 % (7.1.11, low speed): still ACK and DATA."""
    b = Bench(host_period=26.6875 * (1 + skew))
    b.idle(20)
    b.send(token("SETUP"))
    pkt, ta = b.reply(b.send(data_packet("DATA0", GET_DESCRIPTOR)))
    assert pkt == bytes([PID["ACK"]]) and turnaround_ok(ta)
    answer = data_packet("DATA1", list(range(8)))
    b.load_reply(answer)
    pkt, ta = b.reply(b.send(token("IN")))
    assert pkt == answer and turnaround_ok(ta)
