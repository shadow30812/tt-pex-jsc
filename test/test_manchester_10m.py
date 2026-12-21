"""Short, preloaded digital burst at the minimum codec bit period."""
import cocotb

from chip_timing import CLK_PS
from test import check_manchester


@cocotb.test()
async def manchester_10m(dut):
    assert CLK_PS == 25000
    await check_manchester(dut, 4, 1.0)
