"""Helpers shared by the unit benches."""
import os
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge


def rng_for(dut):
    seed = os.environ.get("SEED") or str(random.randrange(2**32))
    dut._log.info(f"SEED={seed}")
    return random.Random(int(seed))


async def start(dut, period_ns=20):
    """Start the clock and hold rst for 3 cycles. Returns after the edge that ends reset."""
    cocotb.start_soon(Clock(dut.clk, period_ns, unit="ns").start())
    dut.rst.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst.value = 0


async def cycle(dut):
    """Advance to the next cycle. Inputs written after this return apply to that cycle;
    call settle() before reading outputs of the same cycle."""
    await RisingEdge(dut.clk)


async def settle():
    await ReadOnly()
