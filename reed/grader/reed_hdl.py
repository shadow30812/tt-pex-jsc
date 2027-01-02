"""Fresh programming per invocation, external pad and FIFO checks."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge, ClockCycles
from test import Pex, reset, R
from judge import CASES, trial, assemble


async def run(dut, image, payload, grant, model):
    await reset(dut)
    h = Pex(dut)
    dut.uio_drv.value = (1-grant)<<2
    await h.load(0, image.words)
    await h.configure(0, image.config)
    for i in range(13,16):
        await h.set_owner(i, 2)
    await h.enable(1)
    await h.push(0,[len(payload),*payload])
    samples = []
    phase = 0

    async def sample():
        nonlocal phase
        while True:
            await FallingEdge(dut.clk)
            pads = int(dut.uo_out.value) >> 2
            if not phase and pads&1:
                phase = 1
                dut.uio_drv.value = grant<<2
            elif phase==1 and pads&2:
                phase = 2
            elif phase==2 and not pads&2:
                phase = 3
            elif phase==3:
                phase = 4
                dut.uio_drv.value = (1-grant)<<2
            samples.append(pads)

    await FallingEdge(dut.clk)
    observer = cocotb.start_soon(sample())
    await h.run(0)
    await ClockCycles(dut.clk, len(model)+80)
    observer.cancel()
    start = next(i for i,v in enumerate(samples) if v)
    assert start>=8
    trace = samples[start:]
    target = model[next(i for i,v in enumerate(model) if v):]
    assert trace[:len(target)]==target and not any(trace[len(target):])
    assert (await h.read(R.STATUS)) & 0x101 == 1
    assert (await h.eread(0,'FIFO_STAT')) & 255 == 16
    assert (await h.pop(0,1))[1]==[grant]
    return trace[:len(target)]


@cocotb.test()
async def packets(dut):
    image = assemble(Path(os.environ['ANSWER']).read_text())
    data = []
    for grant in (0,1):
        for payload in CASES:
            model = trial(image, payload, grant)
            data.append(await run(dut,image,payload,grant,model))
    path = Path(os.environ['PEX_CAPTURES'])/'result.json'
    path.write_text(json.dumps(data,separators=(',',':'))+'\n')
