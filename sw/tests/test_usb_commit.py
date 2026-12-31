"""Exercise the two control writes with the pin-level USB cable model."""
import pytest
import pexasm
from bench import usb
from helpers import go, install, owner
from host.pex_usb_commit import commit_sources
from pexsim import Chip


def test_commit_parameters():
    for bad in (0, -1, 128, True, 1.0, None):
        with pytest.raises(ValueError, match='address'):
            commit_sources(bad)
    for address in range(1, 128):
        match, line = map(pexasm.assemble, commit_sources(address))
        assert len(match.words) <= 64 and len(line.words) <= 64
        expected = usb.token('IN', address)
        pos = line.labels['assigned']
        assert line.words[pos:pos+2] == [0x8000 | expected[2], 0x8000 | expected[1]]


@pytest.mark.parametrize('address', [1, 7, 30, 63, 64, 127])
def test_commit_on_ack(address):
    chip = Chip(n_engines=2, imem_depth=64, fifo_depth=4,
                has_codec=[False, True], has_crc=[True, False])
    match, line = map(pexasm.assemble, commit_sources(address))
    install(chip, 0, match, start=False, CLKDIV_INT=1)
    install(chip, 1, line, start=False, CLKDIV_INT=1, CDC_CTRL=usb.USB_CTRL,
            CDC_BITP=64, CDC_PINS=usb.DP, CDC_SYNC=0x8000, CDC_SMASK=0xFF00)
    for pin in (usb.DP, usb.DM):
        owner(chip, pin, 3)
    for pin in (13, 14):
        owner(chip, pin, 2)
    go(chip, 0, 1)
    cable = usb.UsbCable(chip, 4)
    cable.idle(10)

    def transaction(packet, expected=None):
        result, delay = cable.reply(cable.send(packet))
        assert result == expected
        if expected is not None:
            assert 2 <= delay <= 7.5

    ack = bytes([usb.PID['ACK']])
    status = usb.data_packet('DATA1', [])
    for old_addr, code, value, before, after in ((0, 5, address, 0, 1), (address, 9, 1, 1, 3)):
        setup = usb.token('SETUP', old_addr)
        token = usb.token('IN', old_addr)
        req = usb.data_packet('DATA0', [0, code, value, 0, 0, 0, 0, 0])
        transaction(setup)
        transaction(req, ack)
        transaction(ack)  # no status IN yet
        assert cable.out['uo_out'] >> 2 & 3 == before
        transaction(setup)
        transaction(req, ack)
        transaction(token, status)
        transaction(token, status)
        assert cable.out['uo_out'] >> 2 & 3 == before
        transaction(ack)
        assert cable.out['uo_out'] >> 2 & 3 == after
        transaction(token)
