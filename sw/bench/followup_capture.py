"""Additional device and audio tests, scored separately from the draw."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge
from cocotb.utils import get_sim_time
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare
from bench.sigrok_capture import record

CASES = {"tdm_audio": [0x8001, 0x7FFE, 0x5555, 0xAAAA],
         "tlc5620": [0x25A << 5], "nrf24l01": [0x252A]}


async def transaction(dut, name):
    pex = await prepare(dut, name, 3, 10, CASES[name])
    dut.g8.value = 0

    async def target():
        value = 0
        if name == "tdm_audio":
            await RisingEdge(dut.scl)
            assert int(dut.uio_out.value) & 4
            last = get_sim_time("ps")
            for _ in range(64):
                await RisingEdge(dut.scl)
                now = get_sim_time("ps")
                assert now - last == 40 * CLK_PS
                last = now
                assert not int(dut.uio_out.value) & 4
                value = 2*value + int(dut.sda.value)
            assert value == 0x80017FFE5555AAAA
        elif name == "tlc5620":
            # Wait for the engine to take ownership before sampling clocks.
            while int(dut.uio_oe.value) != 7:
                await RisingEdge(dut.clk)
            for _ in range(11):
                await FallingEdge(dut.scl)
                assert int(dut.uio_out.value) & 4
                value = 2*value + int(dut.sda.value)
            assert value == 0x25A
            await ClockCycles(dut.clk, 25)
            assert not int(dut.uio_out.value) & 4
        else:
            for i in reversed(range(16)):
                await RisingEdge(dut.scl)
                assert not int(dut.uio_out.value) & 4
                value = 2*value + int(dut.sda.value)
                await FallingEdge(dut.scl)
                if i:
                    dut.g8.value = (0x0E00 >> (i-1)) & 1
            assert value == 0x252A

    monitor = cocotb.start_soon(target())
    await pex.run(0)
    await monitor
    await ClockCycles(dut.clk, 100)
    assert int(dut.uio_oe.value) == 7
    assert int(dut.uio_out.value) & 6 == (0 if name == "tdm_audio" else 4)
    if name == "nrf24l01":
        _, result = await pex.pop(0, 1)
        assert result == [0x0E]


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(name=list(CASES))
async def capture(dut, name):
    assert CLK_PS == 20000
    await record(dut, name, transaction, "sda scl uio_out g8", (name,))
