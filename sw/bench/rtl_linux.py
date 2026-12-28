"""Linux USB/IP control URBs translated to full-speed transactions on G2/G3."""
import os
import socket
import struct
import subprocess
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge
from test_usb_fs_device import device, U, firmware
from host.pex_usb_ep0 import EndpointZero


@cocotb.test()
async def enumerate_usb(dut):
    pex, exchange, _ = await device(dut)
    ep = EndpointZero(pex, firmware("usb_fs_dev").words)
    wire = []

    async def sample():
        while True:
            await FallingEdge(dut.clk)
            if int(dut.uio_oe.value) & 12 == 12:
                v = int(dut.uio_out.value)
                wire.append(((v >> 3) & 1, (v >> 2) & 1))

    cocotb.start_soon(sample())

    async def transfer(setup):
        dut._log.info('EP0 %s', setup.hex())
        await exchange(U.token("SETUP", ep.addr), gap=8)
        await exchange(U.data_packet("DATA0", setup), bytes([U.PID["ACK"]]))
        if not await ep.setup():
            await exchange(U.token("IN", ep.addr), bytes([0x1e]))
            return -32, b''
        data = bytearray()
        while ep.packets:
            packet = U.data_packet('DATA%d' % ep.toggle, ep.packets[0])
            await ep.queue()
            wire.clear()
            await exchange(U.token("IN", ep.addr), packet)
            raw, end = U.usb_decode(wire + [(0, 1)]*12, 4)
            assert end and raw[1:] == packet
            data.extend(raw[2:-2])
            await exchange(bytes([U.PID["ACK"]]))
            assert await ep.acknowledge()
        if setup[0] & 128:
            await exchange(U.token("OUT", ep.addr), gap=8)
            await exchange(U.data_packet("DATA1", []), bytes([U.PID["ACK"]]))
        return 0, bytes(data)

    # vhci handles addressing locally. Give the simulated bus its own address.
    assert await transfer(bytes.fromhex('0005070000000000')) == (0, b'')
    if not os.getenv('PEX_LINUX_USB'):
        for req in ['8006000100004000','8006000200000900','8006000200001200','0009010000000000']:
            assert (await transfer(bytes.fromhex(req)))[0] == 0
        assert ep.config == 1
        from cocotb.triggers import Timer, ClockCycles
        from regs import pex_regs as R

        async def se0():
            while True:
                await FallingEdge(dut.clk)
                await Timer(1, unit="ps")
                assert not (int(dut.uio_oe.value) & 12)
                dut.uio_drv.value = 0xf3

        # Sample prolonged SE0 over SPI. The service restores address zero.
        reset_line = cocotb.start_soon(se0())
        await ClockCycles(dut.clk, 10)
        assert not (await pex.read(R.GPIO_IN_LO) & 12)
        await Timer(10, unit="ms")
        assert not (await pex.read(R.GPIO_IN_LO) & 12)
        reset_line.cancel()
        fw = firmware("usb_fs_dev").words
        await pex.ewrite(1, "DBG", 1)
        await pex.load(1, fw[12:14], start=12)
        await pex.ewrite(1, "PC", 0)
        await pex.run(1)
        ep = EndpointZero(pex, fw)
        await exchange(U.token("IN", 7))
        for req in ['8006000100000800', '0005030000000000', '0009010000000000']:
            assert (await transfer(bytes.fromhex(req)))[0] == 0
        assert (ep.addr, ep.config) == (3, 1)
        return
    helper = Path(__file__).resolve().parents[2]/'tools/frozen/vhci.py'
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        server.settimeout(10)
        proc = subprocess.Popen(['sudo','-n','python3', str(helper), str(server.getsockname()[1])])
        with server.accept()[0] as conn:
            conn.settimeout(15)
            seen = set()
            while not ep.config:
                header = conn.recv(48, socket.MSG_WAITALL)
                assert len(header) == 48
                cmd, seq, _, direction, endpoint, _, size = struct.unpack('!7I', header[:28])
                assert cmd == 1 and endpoint == 0 and (direction or not size)
                status, data = await transfer(header[40:])
                assert len(data) <= size
                conn.sendall(struct.pack('!5Iiiiii8x', 3, seq, 0, 0, 0, status, len(data), 0, 0, 0) + data)
                if not status:
                    seen.add(header[40:44].hex())
            assert proc.wait(timeout=15) == 0
            assert {'80060001','80060002','00090100'} <= seen
