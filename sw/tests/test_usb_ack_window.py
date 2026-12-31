"""The scheduled peer may commit only after a fresh, timely status ACK."""

import pexasm
import pytest
from bench import usb
from helpers import go, install, owner
from host.pex_usb_commit import commit_sources
from host.pex_usb_sequence import images
from pexsim import Chip


@pytest.mark.parametrize('sequence', [False, True])
@pytest.mark.parametrize('release_gap, accepts', [(26, True), (27, False)])
def test_status_ack_deadline(sequence, release_gap, accepts):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    addr = 30
    match, line = images() if sequence else map(pexasm.assemble, commit_sources(addr))
    install(chip, 0, match, start=False, CLKDIV_INT=1)
    install(chip, 1, line, start=False, CLKDIV_INT=1, CDC_CTRL=usb.USB_CTRL,
            CDC_BITP=64, CDC_PINS=usb.DP, CDC_SYNC=0x8000, CDC_SMASK=0xff00)
    for pin in (usb.DP, usb.DM):
        owner(chip, pin, 3)
    for pin in (13, 14):
        owner(chip, pin, 2)
    go(chip, 0, 1)
    cable = usb.UsbCable(chip, 4)
    cable.idle(10)
    ack = bytes([usb.PID['ACK']])
    zlp = usb.data_packet('DATA1', [])

    def exchange(packet, expected=None):
        actual, delay = cable.reply(cable.send(packet))
        assert actual == expected
        if expected is not None:
            assert 2 <= delay <= 7.5
        return cable.out['uo_out'] >> 2 & 3

    for current, request, value, old, new in (
        (0, 5, addr, 0, 1), (addr, 9, 1, 1, 3),
    ):
        request_data = usb.data_packet('DATA0', [0, request, value, 0, 0, 0, 0, 0])
        token = usb.token('IN', current)
        assert exchange(usb.token('SETUP', current)) == old
        assert exchange(request_data, ack) == old
        assert exchange(token, zlp) == old
        last_drive = max(i for i, driver in enumerate(cable.drivers)
                         if driver == 'engine 1 codec')
        # The final four clocks of EOP are J before device output releases.
        # These gaps are 30/31 clocks after the end of SE0 in this peer.
        while cable.t - last_drive - 1 < release_gap:
            cable.step()
        assert cable.t - last_drive - 1 == release_gap
        assert exchange(ack) == (new if accepts else old)
        if not accepts:
            assert exchange(token, zlp) == old
            # Another device answers the next IN on the same simulated bus.
            # That device's normal handshake cannot complete this request.
            assert exchange(usb.token('IN', current ^ 1)) == old
            assert exchange(usb.data_packet('DATA1', [0xA5])) == old
            assert exchange(ack) == old
            assert exchange(token, zlp) == old
            assert exchange(ack) == new
        assert exchange(ack) == new
        assert exchange(token) == new


@pytest.mark.parametrize('sequence', [False, True])
def test_unhandled_packet_closes_ack_window(sequence):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    match, line = images() if sequence else map(pexasm.assemble, commit_sources(30))
    install(chip, 0, match, start=False, CLKDIV_INT=1)
    install(chip, 1, line, start=False, CLKDIV_INT=1, CDC_CTRL=usb.USB_CTRL,
            CDC_BITP=64, CDC_PINS=usb.DP, CDC_SYNC=0x8000, CDC_SMASK=0xff00)
    for pin in (usb.DP, usb.DM):
        owner(chip, pin, 3)
    for pin in (13, 14):
        owner(chip, pin, 2)
    go(chip, 0, 1)
    cable = usb.UsbCable(chip, 4)
    cable.idle(10)
    ack = bytes([usb.PID['ACK']])

    def exchange(packet):
        return cable.reply(cable.send(packet))[0]

    assert exchange(usb.token('SETUP', 0)) is None
    assert exchange(usb.data_packet('DATA0', [0, 5, 30, 0, 0, 0, 0, 0])) == ack
    assert exchange(usb.token('IN', 0)) == usb.data_packet('DATA1', [])
    assert chip.engines[1].status_word() & 0x200
    # A normal transaction addressed elsewhere cannot re-open the window.
    assert exchange(usb.token('IN', 1)) is None
    assert chip.engines[1].status_word() & 0x400
    assert cable.out['uo_out'] >> 2 & 3 == 0
    assert exchange(usb.token('IN', 0)) == usb.data_packet('DATA1', [])
    assert chip.engines[1].status_word() & 0x200
    assert exchange(ack) is None
    assert cable.out['uo_out'] >> 2 & 3 == 1
