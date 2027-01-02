"""Cocotb image replay. Record only protocol edges, not management SPI."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from bench.rtl_autonomy import now
from test import Pex, reset, R
import pexasm
from transport import cases, peer, check


async def trial(dut, i, fw, case):
    await FallingEdge(dut.clk)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk,10)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk,5)
    h = Pex(dut)
    await h.load(0,fw.words)
    await h.configure(0,fw.config)
    await h.enable(1)
    for pin in range(13,19):
        await h.set_owner(pin,2)
    if case['tx']:
        await h.push(0,case['tx'])
    dut.g8.value = case['initial']
    edges = []

    async def observe():
        pads = 0
        while True:
            await FallingEdge(dut.clk)
            new = int(dut.uo_out.value) >> 2
            if new != pads:
                pads = new
                edges.append([now(),pads])
                dut.g8.value = peer(i,case,edges)

    observer = cocotb.start_soon(observe())
    # Start the management SPI enable frame at a consistent clock phase.
    await FallingEdge(dut.clk)
    await h.run(0)
    await ClockCycles(dut.clk,case['cycles'])
    observer.cancel()
    assert (await h.read(R.STATUS)) & 0x101 == 1, "completion"
    count = (await h.eread(0,'FIFO_STAT') >> 4) & 15
    rx = (await h.pop(0,count))[1] if count else []
    check(i,case,edges,rx)
    return dict(edges=edges,rx=rx)


@cocotb.test()
async def replay(dut):
    await reset(dut)
    folder = Path(os.environ['DRAW_IMAGES'])
    records = {}
    for key in os.environ['DRAW_IDS'].split():
        i = int(key)
        fw = pexasm.assemble((folder/f'{i:02}.pex').read_text())
        records[key] = [await trial(dut,i,fw,c) for c in cases(i)]
        Path(os.environ['PEX_CAPTURES'],'result.json').write_text(json.dumps(records)+'\n')
