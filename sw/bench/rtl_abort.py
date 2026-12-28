"""Interrupt EP0 while an address, a queued reply or a STALL is outstanding."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from test_usb_fs_device import device, U, firmware
from host.pex_usb_ep0 import EndpointZero, DEVICE
from bench.rtl_autonomy import save
from regs import pex_regs as R


@cocotb.test(timeout_time=20, timeout_unit='ms')
async def abort(dut):
    pex, exchange, _ = await device(dut)
    images = [firmware(n).words for n in ('usb_fs_crc','usb_fs_dev')]
    ep = EndpointZero(pex, images[1])
    ack = bytes([U.PID['ACK']])
    log = []

    async def setup(req):
        await exchange(U.token('SETUP', ep.addr), gap=8)
        await exchange(U.data_packet('DATA0', bytes.fromhex(req)), ack)
        return await ep.setup()

    async def se0():
        while True:
            await FallingEdge(dut.clk)
            await Timer(1, unit='ps')
            assert not (int(dut.uio_oe.value) & 12)
            dut.uio_drv.value = 0xf3

    async def recover(case):
        # One full reset, plus two direct injections of the qualified event.
        if case == 'queued':
            task = cocotb.start_soon(se0())
            await ClockCycles(dut.clk,10)
            assert not (await pex.read(R.GPIO_IN_LO) & 12)
            await Timer(10,unit='ms')
            assert not (await pex.read(R.GPIO_IN_LO) & 12)
            task.cancel()
        levels = await ep.recover_reset(*images)
        assert not (ep.addr or ep.config or ep.pending or ep.packets or ep.stalled)
        await exchange(U.token('IN', 7))
        await exchange(U.token('IN', 9))
        await exchange(U.token('IN'), bytes([U.PID['NAK']]))
        assert await setup('8006000100000400')
        await ep.queue()
        await exchange(U.token('IN'), U.data_packet('DATA1', DEVICE[:4]))
        await exchange(ack)
        assert await ep.acknowledge()
        await exchange(U.token('OUT'), gap=8)
        await exchange(U.data_packet('DATA1', []), ack)
        log.append([case, levels])
        return levels

    assert await setup('0005090000000000')
    await ep.queue()
    assert ep.pending == (5,9)
    assert (await recover('address'))[1] & 15
    assert await setup('0005070000000000')
    await ep.queue()
    await exchange(U.token('IN'), U.data_packet('DATA1', []))
    await exchange(ack)
    assert await ep.acknowledge() and ep.addr == 7
    assert await setup('8006000100001200')
    await ep.queue()
    assert len(ep.packets) == 3
    assert (await recover('queued'))[1] & 15 == 4
    assert not await setup('8006000600000a00')
    await exchange(U.token('IN'), bytes([0x1e]))
    await recover('stall')
    save('abort', log)
