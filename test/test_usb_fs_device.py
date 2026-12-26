"""Full-speed endpoint zero over the SPI bridge and G2/G3."""
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from chip_timing import CLK_PS
from test import Pex, reset

for folder in ("sw", "sw/tests"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))
from bench import usb as U
from helpers import firmware


async def device(dut):
    assert CLK_PS == 20832
    await reset(dut)
    pex = Pex(dut)
    for i, name in enumerate(("usb_fs_crc", "usb_fs_dev")):
        fw = firmware(name)
        assert len(fw.words) <= 64
        await pex.load(i, fw.words)
        await pex.configure(i, {**fw.config, "CLKDIV_INT": 1})
    await pex.configure(1, {"CDC_CTRL": U.USB_CTRL | 0x400, "CDC_BITP": 64,
                            "CDC_PINS": 2, "CDC_SYNC": 0x8000, "CDC_SMASK": 0xFF00})
    for pin, owner in ((2, 3), (3, 3), (19, 2)):
        await pex.set_owner(pin, owner)
    pending, bus = [], []

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            mask = (int(dut.uio_oe.value) >> 2) & 3
            assert mask in (0, 3)
            assert not (pending and mask)
            pins = int(dut.uio_out.value)
            level = pending.pop(0) if pending else (1, 0)
            if mask:
                level = ((pins >> 2) & 1, (pins >> 3) & 1)
            dut.uio_drv.value = 0xF3 | (level[0] << 2) | (level[1] << 3)
            bus.append((level, mask))

    cocotb.start_soon(cable())
    await pex.enable(3)
    await pex.run(0)
    await pex.run(1)
    await ClockCycles(dut.clk, 100)

    async def exchange(packet, expected=None, gap=None):
        symbols = U.usb_symbols(bytes([U.SYNC]) + packet)
        length = (len(symbols) - 1) * 4
        pending.extend((dm, dp) for dp, dm in U.usb_wave(symbols, 4)[:length])
        end = len(bus) + length
        # Measure from the end of SE0 to the first driven K symbol.
        if gap is not None:
            await ClockCycles(dut.clk, length + gap)
            assert not any(oe for _, oe in bus[end:])
            return
        await ClockCycles(dut.clk, length + 64)
        while bus[-1][1]:
            await ClockCycles(dut.clk, 1)
        await ClockCycles(dut.clk, 12)
        response = bus[end:]
        k = next((i for i, (lv, oe) in enumerate(response) if oe and lv == (0, 1)), None)
        dut._log.info(f"host {packet.hex()} response delay {k} cycles")
        if expected is None:
            assert not any(oe for _, oe in response)
            return
        assert k is not None
        data, eop = U.usb_decode([(dm, dp) for (dp, dm), _ in response], 4)
        assert eop and data == bytes([U.SYNC]) + expected, (data, expected)
        assert 8 <= k <= 30, k
        assert k * CLK_PS <= 625000
        dut._log.info(f"device {data[1:].hex()} EOP={eop}, turnaround {k/4} bit times")

    async def queue_reply(packet):
        body = packet[1:]
        words = [packet[0] | ((len(body) - 1) << 8)] + [
            int.from_bytes(body[i:i+2], "little") for i in range(0, len(body), 2)]
        assert 2 <= len(words) <= 6
        await pex.push(1, words[:4])
        if len(words) > 4:
            await pex.push(0, [len(words) - 5, *words[4:]])

    return pex, exchange, queue_reply


@cocotb.test(timeout_time=4, timeout_unit="ms")
async def control_read(dut):
    pex, exchange, queue_reply = await device(dut)
    setup = bytes(U.GET_DESCRIPTOR[:6] + [4, 0])
    await exchange(U.token("IN", addr=1))
    await exchange(U.token("IN", endp=1))
    bad_token = bytearray(U.token("IN"))
    bad_token[-1] ^= 0x08
    await exchange(bad_token)
    # Reject even a correct CRC when SETUP is short or the PID is wrong.
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", []))
    # Streaming is speculative. Discard the one packed word on rejection.
    assert (await pex.pop(0, 1))[1] == [0]
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA1", setup))
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", setup, corrupt=True))
    _, rejected = await pex.pop(0, 4)
    assert b"".join(w.to_bytes(2, "little") for w in rejected) == setup
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", setup), bytes([U.PID["ACK"]]))
    await exchange(U.token("IN"), bytes([U.PID["NAK"]]))
    _, words = await pex.pop(0, 4)
    assert b"".join(w.to_bytes(2, "little") for w in words) == setup
    answer = U.data_packet("DATA1", U.DEVICE_DESC[:4])
    await queue_reply(answer)
    await exchange(U.token("IN"), answer)
    await exchange(bytes([U.PID["ACK"]]))
    await exchange(U.token("OUT"), gap=8)
    await exchange(U.data_packet("DATA1", [], corrupt=True))
    await exchange(U.token("OUT"), gap=8)
    await exchange(U.data_packet("DATA1", []), bytes([U.PID["ACK"]]))
    # A second queued packet exercises stuffing in the device transmitter.
    stuffed = U.data_packet("DATA1", [0xFF, 0xFF, 0x7E, 0xFF])
    await queue_reply(stuffed)
    await exchange(U.token("IN"), stuffed)
    await exchange(bytes([U.PID["ACK"]]))
    assert (await pex.eread(0, "FIFO_STAT")) & 0xFF == 0


@cocotb.test(timeout_time=15, timeout_unit="ms")
async def enumeration(dut):
    """Reference USB host and independent SPI service, with inter-transaction idle time."""
    import struct
    from host.pex_usb_ep0 import EndpointZero
    pex, exchange, _ = await device(dut)
    ep = EndpointZero(pex, firmware("usb_fs_dev").words)
    addr = 0

    async def request(kind, req, value, length, expected, retry=False):
        setup = struct.pack("<BBHHH", kind, req, value, 0, length)
        await exchange(U.token("SETUP", addr), gap=8)
        await exchange(U.data_packet("DATA0", setup), bytes([U.PID["ACK"]]))
        await ep.setup()
        for offset in range(0, max(1, len(expected)), 8):
            pid = "DATA0" if offset // 8 % 2 else "DATA1"
            packet = U.data_packet(pid, expected[offset:offset+8])
            await ep.queue()
            await exchange(U.token("IN", addr), packet)
            if retry and offset == 0:
                assert not await ep.acknowledge()
                await ep.queue()
                await exchange(U.token("IN", addr), packet)
            await exchange(bytes([U.PID["ACK"]]))
            assert await ep.acknowledge()
        assert not ep.packets
        if kind == 0x80:
            await exchange(U.token("OUT", addr), gap=8)
            await exchange(U.data_packet("DATA1", []), bytes([U.PID["ACK"]]))
        dut._log.info(f"EP0 addr={addr} request={req} value={value:04x} length={length} passed")

    # A failed CRC still leaves speculative words. The service must drain
    # them without applying the untrusted SET_ADDRESS request.
    await exchange(U.token("SETUP"), gap=8)
    await exchange(U.data_packet("DATA0", struct.pack("<BBHHH", 0, 5, 9, 0, 0), corrupt=True))
    try:
        await ep.setup()
    except ValueError as err:
        assert str(err) == "SETUP validation failed"
    else:
        raise AssertionError("accepted corrupt SET_ADDRESS")
    assert ep.addr == 0 and not (await pex.eread(0, "FIFO_STAT") & 0xF0)
    descriptor = bytes.fromhex("1201000200000008ffff0100000100000001")
    config = bytes.fromhex("0902120001010080320904000000ff000000")
    await request(0x80, 6, 0x100, 8, descriptor[:8], retry=True)
    await request(0, 5, 7, 0, b"", retry=True)
    addr = 7
    assert ep.addr == addr
    await exchange(U.token("IN", 0))
    await exchange(U.token("IN", addr), bytes([U.PID["NAK"]]))
    await request(0x80, 6, 0x100, 18, descriptor)
    await request(0x80, 6, 0x200, 9, config[:9])
    await request(0x80, 6, 0x200, 255, config)
    await request(0x80, 8, 0, 1, b"\x00")
    await request(0, 9, 1, 0, b"")
    await request(0x80, 8, 0, 1, b"\x01")
    assert ep.config == 1
