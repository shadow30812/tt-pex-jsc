"""Fixed device transactions through the SPI loader and external pins at 50 MHz."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, ValueChange
from cocotb.utils import get_sim_time
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare


def now():
    return int(get_sim_time("ps")) // CLK_PS


async def clocks(dut, count):
    bits = 0
    for _ in range(count):
        await RisingEdge(dut.scl)
        assert int(dut.uio_oe.value) == 7
        assert not int(dut.uio_out.value) & 4
        bits = 2*bits + int(dut.sda.value)
    return bits


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def nes_pad(dut):
    pex = await prepare(dut, "nes_pad", 2, 50, [])
    dut.g8.value = 1

    async def controller():
        await RisingEdge(dut.sda)
        t = now()
        await FallingEdge(dut.sda)
        assert now()-t == 600
        for i in range(8):
            dut.g8.value = (0x96 >> i) & 1
            await RisingEdge(dut.scl)
            assert now()-t == 900 + i*600
            await FallingEdge(dut.scl)
            assert now()-t == 1200 + i*600

    target = cocotb.start_soon(controller())
    await pex.run(0)
    await target
    await ClockCycles(dut.clk, 80)
    _, reply = await pex.pop(0, 1)
    assert reply == [0x9600]


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def hx711(dut):
    pex = await prepare(dut, "hx711", 1, 25, [])
    dut.g8.value = 1
    await pex.run(0)
    await ClockCycles(dut.clk, 400)
    assert not int(dut.sda.value)
    dut.g8.value = 0
    for bit in range(23, -2, -1):
        await RisingEdge(dut.sda)
        start = now()
        await ClockCycles(dut.clk, 5)
        dut.g8.value = (0xAB0197 >> bit) & 1 if bit >= 0 else 1
        await FallingEdge(dut.sda)
        assert now()-start == 50
    await ClockCycles(dut.clk, 100)
    _, reply = await pex.pop(0, 2)
    assert reply == [0xAB01, 0x97]


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(name=["flash_id", "sd_idle"])
async def read_device(dut, name):
    sd = name == "sd_idle"
    pex = await prepare(dut, name, 3, 40 if sd else 10,
                        [0x4000, 0, 0x95] if sd else [0x9F00])
    dut.g8.value = 1

    async def device():
        if sd:
            for _ in range(80):
                await RisingEdge(dut.scl)
                assert int(dut.uio_out.value) & 5 == 5
        command = await clocks(dut, 48 if sd else 8)
        assert command == (0x400000000095 if sd else 0x9F)
        reply = 0xFF01 if sd else 0xEF4014
        for i in range(15 if sd else 23, -1, -1):
            await FallingEdge(dut.scl)
            dut.g8.value = (reply >> i) & 1
            await RisingEdge(dut.scl)
            assert not int(dut.uio_out.value) & 4
        if sd:
            for _ in range(8):
                await RisingEdge(dut.scl)
                assert int(dut.uio_out.value) & 5 == 5

    target = cocotb.start_soon(device())
    await pex.run(0)
    await target
    await ClockCycles(dut.clk, 240)
    assert int(dut.uio_out.value) & 6 == 4
    _, result = await pex.pop(0, 1 if sd else 3)
    assert result == ([0xFF01] if sd else [0xEF, 0x40, 0x14])


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(name=["max7219", "tlc5947"])
async def display(dut, name):
    grayscale = name == "tlc5947"
    values = [i*173 for i in range(23, -1, -1)]
    words = [v << 4 for v in values] if grayscale else [0x0A07]
    pex = await prepare(dut, name, 3, 16, words[:4])

    async def receiver():
        data = await clocks(dut, 288 if grayscale else 16)
        await FallingEdge(dut.scl)
        await ValueChange(dut.uio_out)
        assert int(dut.uio_out.value) & 6 == 4
        if grayscale:
            assert [(data >> (12*i)) & 4095 for i in range(24)] == [i*173 for i in range(24)]
        else:
            assert data == 0x0A07

    panel = cocotb.start_soon(receiver())
    await pex.run(0)
    await pex.send(0, words[4:])
    await panel
