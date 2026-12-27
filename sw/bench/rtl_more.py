"""Unscored follow-ups. Only the simulated SWIM target drives response bits."""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge
from chip_timing import CLK_PS, tick_divider
from bench.rtl_clocked import prepare
from bench.sigrok_capture import record


async def swim(dut, reply):
    pex = await prepare(dut, "swim_srst", 1, 12, [])
    await pex.configure(0, tick_divider(4_000_000))

    async def target():
        for _ in range(5):
            await RisingEdge(dut.sda)
        await ClockCycles(dut.clk, 25)
        assert not int(dut.uio_oe.value)
        if reply:
            dut.uio_drv.value = 0xfe
            await ClockCycles(dut.clk, reply)
            assert not int(dut.uio_oe.value)
            dut.uio_drv.value = 0xff

    peer = cocotb.start_soon(target())
    await pex.run(0)
    await peer
    await ClockCycles(dut.clk, 420)
    assert (await pex.pop(0, 1))[1] == [{25: 1, 250: 0, 0: 3}[reply]]


async def remote(dut):
    pex = await prepare(dut, "rc6", 1, 4444, [0x0511])
    await pex.run(0)
    await ClockCycles(dut.clk, 1_340_000)


async def power(dut):
    word = 0x7fff
    for i, byte in enumerate((1, 0x55, 0x54)):
        char = byte << 1 | (1 - byte.bit_count() % 2) << 9 | 1 << 10
        word |= char << (15 + 11*i)
    pex = await prepare(dut, "qi_strength", 1, 2500, [(word >> n) & 65535 for n in (0, 16, 32)])
    await pex.run(0)
    await ClockCycles(dut.clk, 1_300_000)


@cocotb.test(timeout_time=36, timeout_unit="ms")
@cocotb.parametrize(name=["swim", "swim_nack", "swim_absent", "ir_rc6", "qi"])
async def more(dut, name):
    assert CLK_PS == 20000
    if name.startswith("swim"):
        await record(dut, name, swim, "sda", ({"swim": 25, "swim_nack": 250, "swim_absent": 0}[name],))
    else:
        await record(dut, name, remote if name == "ir_rc6" else power, "sda", ())
