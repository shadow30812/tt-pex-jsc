"""Time responses from the external USB pads without changing the release peer."""
import cocotb
from cocotb.triggers import FallingEdge, ReadOnly
from test_usb_fs_device import device as connect


async def device(dut):
    pex, exchange, queue = await connect(dut)

    async def timed(packet, expected=None, gap=None):
        delays = []

        async def observe():
            cycle = 0
            se0 = None
            while True:
                await FallingEdge(dut.clk)
                await ReadOnly()
                driven = int(dut.uio_oe.value) >> 2 & 3
                if not driven and not (int(dut.uio_drv.value) & 12):
                    se0 = cycle
                if driven and (int(dut.uio_out.value) & 12) == 8 and se0 is not None:
                    delays.append(cycle-se0-1)
                    return
                cycle += 1

        monitor = cocotb.start_soon(observe())
        try:
            await exchange(packet, expected, gap)
        finally:
            monitor.cancel()
        if expected is not None:
            assert len(delays) == 1, delays
            assert 8 <= delays[0] <= 30
            return delays[0]

    return pex, timed, queue
