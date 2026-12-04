"""USB low-speed device firmware (sw/firmware/usb_dev.pex + usb_crc.pex) on pexsim, against a
reference USB host.

The chip is the hardened variant: the codec in engine 1 (usb_dev), the CRC unit in engine 0
(usb_crc). The reference host is written from USB 2.0 chapter 8, not from isa.md: tokens with
their CRC-5 (8.3.5.1), data packets with CRC-16 (8.3.5.2), handshakes, and the device's
turnaround of 2 to 7.5 bit times after the end of the host's packet (7.1.18.1). The line
encoding and decoding are shared with test_codec.py through bench.usb. Both share D+ = G0 and
D- = G1, with the 1.5 kOhm D- pull-up giving J when nobody drives."""

import pytest

from helpers import firmware, go, install, owner
from pexsim import Chip
from pexsim import regs as R
from bench.usb import (DEVICE_DESC, DM, DP, GET_DESCRIPTOR, MARK, PID, USB_CTRL,
                       VERDICT, UsbCable, bitp, crc16, data_packet, token, turnaround_ok)


def test_reference_crcs():
    """The reference against published values: SETUP to address 0 is 2D 00 10, and the
    CRC-16 check value of "123456789" is 0xB4C8."""
    assert token("SETUP") == bytes([0x2D, 0x00, 0x10])
    assert crc16(b"123456789") == 0xB4C8


# ------------------------------------------------------------------ bench
class Bench(UsbCable):
    """Load the two USB programs on the model before connecting the reference host."""

    def __init__(self, dev_period=26.6875, host_period=None):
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
        super().__init__(c, dev_period, host_period)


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
