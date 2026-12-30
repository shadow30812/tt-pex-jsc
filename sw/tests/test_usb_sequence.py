"""Exercise the exact two-engine sequence with a cycle-model USB host."""
from bench import usb
from helpers import go, install, owner
from host.pex_usb_sequence import images
from pexsim import Chip


def test_control_script():
    c = Chip(has_codec=[False, True], has_crc=[True, False])
    a, b = images()
    assert [len(a.words), len(b.words)] == [64, 64]
    install(c, 0, a, start=False, CLKDIV_INT=1)
    install(c, 1, b, start=False, CLKDIV_INT=1, CDC_CTRL=usb.USB_CTRL,
            CDC_BITP=64, CDC_PINS=usb.DP, CDC_SYNC=0x8000, CDC_SMASK=0xff00)
    for pin in [usb.DP, usb.DM]:
        owner(c, pin, 3)
    for pin in [13, 14]:
        owner(c, pin, 2)
    go(c, 0, 1)
    cable = usb.UsbCable(c, 4)
    cable.idle(10)

    def check(packet, expected=None):
        payload, delay = cable.reply(cable.send(packet))
        assert payload == expected
        if expected is not None:
            assert 2 <= delay <= 7.5
        return cable.out['uo_out'] >> 2 & 3

    ack = bytes([usb.PID['ACK']])
    for address, request, data, old, new in (
        (0, [128, 6, 0, 1, 0, 0, 2, 0], [18, 1], 0, 0),
        (0, [0, 5, 30, 0, 0, 0, 0, 0], [], 0, 1),
        (30, [0, 9, 1, 0, 0, 0, 0, 0], [], 1, 3),
    ):
        packet = usb.data_packet('DATA0', request)
        for bad in [usb.data_packet('DATA1', request), b'\0' + packet[1:],
                    usb.data_packet('DATA0', request, True), packet+b'\0',
                    packet[:-1], packet[:1]]:
            check(usb.token('SETUP', address))
            check(bad)
            assert check(usb.token('IN', address)) == old
        check(usb.token('SETUP', address))
        check(packet, ack)
        check(usb.token('IN', address), usb.data_packet('DATA1', data))
        for malformed in (ack+b'\0', ack+bytes(2), ack+bytes(3), b'\x5a', b'\x01'):
            assert check(malformed) == old
        check(usb.token('IN', address), usb.data_packet('DATA1', data))
        assert check(ack) == new
        if data:
            check(usb.token('OUT', address))
            check(usb.data_packet('DATA1', []), ack)
