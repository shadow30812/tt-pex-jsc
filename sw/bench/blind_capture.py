"""Capture transactions chosen in quicknet round 35183732."""
import cocotb
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare
from bench.sigrok_capture import record


async def transaction(dut, name):
    rgb = name == "rgb_led_spi"
    radio = name == "cc1101"
    payload = [0x1234, 0x56AB, 0xCDEF] if rgb else [0x0D21] if radio else [0xAC53, 0]
    pex = await prepare(dut, name, 2 if rgb else 3, 10, payload)
    dut.g8.value = int(radio)
    count = 16 * len(payload)
    reply = 0 if rgb or radio else 0x00AC5300

    async def target():
        if radio:
            while int(dut.uio_out.value) & 4 or int(dut.uio_oe.value) != 7:
                await RisingEdge(dut.clk)
            await ClockCycles(dut.clk, 120)
            assert not int(dut.scl.value)
            dut.g8.value = 0
        value = 0
        for i in reversed(range(count)):
            await RisingEdge(dut.scl)
            assert int(dut.uio_oe.value) == (3 if rgb else 7)
            if not rgb:
                assert not int(dut.uio_out.value) & 4
            value = 2*value + int(dut.sda.value)
            await FallingEdge(dut.scl)
            if i:
                dut.g8.value = (reply >> (i-1)) & 1
        assert value == {"rgb_led_spi": 0x123456ABCDEF, "avr_isp": 0xAC530000, "cc1101": 0x0D21}[name]

    monitor = cocotb.start_soon(target())
    await pex.run(0)
    await monitor
    await ClockCycles(dut.clk, 100)
    assert not int(dut.scl.value)
    if not rgb:
        assert bool(int(dut.uio_out.value) & 4) == radio
        _, data = await pex.pop(0, len(payload))
        assert data == ([0] if radio else [0xAC, 0x5300])


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(name=["rgb_led_spi", "avr_isp", "cc1101"])
async def capture(dut, name):
    assert CLK_PS == 20000
    await record(dut, name, transaction, "sda scl uio_out g8", (name,))
