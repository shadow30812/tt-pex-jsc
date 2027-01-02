"""Cocotb pin replay. Use challenge/sim.sh with PEX_GRADER_MODULE=replay."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge

from chip_timing import CLK_PS
from compare import programs
from test import Pex, reset


async def capture(dut, name):
    assert CLK_PS == 20000
    await reset(dut)
    dut.uio_drv.value = 0
    host = Pex(dut)
    images = programs(name)
    for i, image in enumerate(images):
        await host.load(i, image.words)
        await host.configure(i, dict(image.config, CLKDIV_INT=1, CLKDIV_FRAC=0))
    await host.set_owner(13, 2)
    await host.set_owner(14, 3 if len(images) == 2 else 2)
    await host.enable((1 << len(images)) - 1)
    for i in range(len(images)):
        await host.run(i)

    records = []
    for d in range(-10, 11):
        trace = []
        for t in range(100):
            await FallingEdge(dut.clk)
            # Chip.step reports the output ahead of the sampling edge.
            assert int(dut.cs_n.value) == 1 and int(dut.uio_oe.value) == 0
            trace.append(int(dut.uo_out.value) >> 2)
            a = 24 <= t < 31 or 64 <= t < 71
            b = 24+d <= t < 31+d or 80 <= t < 87
            dut.uio_drv.value = (a << 2) | (b << 3)
        records.append(dict(offset=d, trace=trace))
    out = Path(os.environ['PEX_CAPTURES']) / f'{name}.json'
    out.write_text(json.dumps(records) + '\n')


@cocotb.test()
async def dispatch(dut):
    await capture(dut, 'dispatch')


@cocotb.test()
async def dedicated(dut):
    await capture(dut, 'dedicated')


@cocotb.test()
async def mirror(dut):
    await capture(dut, 'mirror')
