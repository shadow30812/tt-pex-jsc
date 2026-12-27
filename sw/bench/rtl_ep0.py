"""Scheduled full-speed requests after addressing. No host OS or PHY."""
import struct
import cocotb
from test_usb_fs_device import device
from bench import usb as U
from host.pex_usb_ep0 import EndpointZero
from helpers import firmware


@cocotb.test(timeout_time=15, timeout_unit="ms")
async def requests(dut):
    pex, exchange, _ = await device(dut)
    ep = EndpointZero(pex, firmware("usb_fs_dev").words)

    async def control(kind, req, value, length, expected, index=0):
        addr = ep.addr
        raw = struct.pack("<BBHHH", kind, req, value, index, length)
        await exchange(U.token("SETUP", addr), gap=8)
        await exchange(U.data_packet("DATA0", raw), bytes([U.PID["ACK"]]))
        supported = await ep.setup()
        if expected is None:
            assert not supported and ep.stalled and not ep.packets
            for _ in range(2):
                await exchange(U.token("IN", addr), b"\x1e")
            return
        assert supported and not ep.stalled
        await exchange(U.token("IN", addr), bytes([U.PID["NAK"]]))
        await ep.queue()
        await exchange(U.token("IN", addr), U.data_packet("DATA1", expected))
        await exchange(bytes([U.PID["ACK"]]))
        assert await ep.acknowledge()
        if kind & 128:
            await exchange(U.token("OUT", addr), gap=8)
            await exchange(U.data_packet("DATA1", []), bytes([U.PID["ACK"]]))

    await control(0, 5, 7, 0, b"")
    assert ep.addr == 7
    await control(0x80, 0, 0, 2, bytes(2))
    await control(0x81, 10, 0, 1, None)
    await control(0, 9, 1, 0, b"")
    assert ep.config == 1
    await control(0x81, 0, 0, 2, bytes(2))
    await control(0x81, 10, 0, 1, None, index=1)
    await control(0x81, 10, 0, 1, bytes(1))
    await control(1, 11, 0, 0, b"")
    await control(0x80, 6, 0x300, 4, None)
    await control(0x80, 8, 0, 1, b"\x01")
    await control(0, 9, 0, 0, b"")
    await control(0x80, 8, 0, 1, b"\x00")
    assert ep.addr == 7 and ep.config == 0
