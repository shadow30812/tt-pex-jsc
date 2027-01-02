"""Observe all four pads in SRAM RTL or M6. One boot and eight FIFO requests."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge, ClockCycles
from test import Pex, reset, R
from peer import Peer
from score import CASES, images, expected, pulse


@cocotb.test()
async def replay(dut):
    await reset(dut)
    dut.uio_drv.value = 0
    host = Pex(dut)
    for i, image in enumerate(images(os.environ['ANSWER'])):
        await host.load(i, image.words)
        await host.configure(i, image.config)
    for pin in range(13, 17):
        await host.set_owner(pin, 2 + (pin == 16))
    await host.enable(3)
    await host.run(0)
    await host.run(1)
    from variant import Little
    peer = (Little if os.environ.get("PEBBLE_ORDER") == "lsb" else Peer)(None, [])
    t = 0
    changes = []
    last = None
    pending = None

    async def sample():
        nonlocal t, last, pending
        while True:
            await FallingEdge(dut.clk)
            if pending:
                peer.accept(t, *pending)
                pending = None
            pads = int(dut.uo_out.value) >> 2
            p = pulse(t)
            inputs = peer.step(t, pads, p) | p << 2
            dut.uio_drv.value = inputs << 2
            assert int(dut.uio_oe.value)==0 and pads < 16
            if last != (pads, inputs):
                changes.append([t, pads, inputs])
                last = pads, inputs
            t += 1

    observer = cocotb.start_soon(sample())
    records = []
    for q, attempts in CASES:
        await ClockCycles(dut.clk, 16)
        start = t
        pending = q, attempts
        await host.push(0, [q])
        while not peer.done:
            await ClockCycles(dut.clk, 64)
            assert t-start < 120000
        await ClockCycles(dut.clk, 2048)
        assert (await host.eread(0, 'FIFO_STAT') >> 4) & 15 == 1
        word = (await host.pop(0,1))[1][0]
        assert word == expected(attempts)
        records.append([start, peer.end, word])
    assert (await host.read(R.STATUS)) & 0x303 == 0
    while peer.pending is not None or peer.echo or peer.pulse:
        await ClockCycles(dut.clk, 1)
    observer.cancel()
    peer.finish()
    path = Path(os.environ['PEX_CAPTURES'])/'result.json'
    path.write_text(json.dumps(dict(records=records, changes=changes),separators=(',',':'))+'\n')
