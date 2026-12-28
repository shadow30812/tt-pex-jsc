"""Derive expected wire values directly from the public round and sample pads."""
import hashlib
import json
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge, ClockCycles, ReadOnly
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare
from bench.rtl_autonomy import save, watch_host, now


@cocotb.test(timeout_time=5, timeout_unit='ms')
@cocotb.parametrize(row=[0, 1, 2])
async def challenge(dut, row):
    assert CLK_PS == 20000
    path = Path(__file__).resolve().parents[2]/'tools/blind/held.json'
    record = json.loads(path.read_text())
    assert record['round'] == 35211092
    signature = bytes.fromhex(record['signature'])
    assert len(signature) == 48
    a,b,c,d = hashlib.sha256(signature).digest()[4*row:4*row+4]
    n, half = 8+a%5, 20+b%13
    request = (256*c+d) % (2**n)
    pex = await prepare(dut, f'held{row}', 1, 1, [])
    await pex.run(0)
    frames, log = [], []
    cocotb.start_soon(watch_host(dut, frames))
    await ClockCycles(dut.clk, 32)

    async def attempt(word, fault):
        samples = []

        async def observe():
            while True:
                await FallingEdge(dut.clk)
                await ReadOnly()
                oe = int(dut.uio_oe.value)
                assert oe in (0,1) and not (oe & int(dut.uio_out.value))
                if oe:
                    samples.append(now())

        task = cocotb.start_soon(observe())
        await FallingEdge(dut.clk)
        for i in reversed(range(n)):
            dut.uio_drv.value = 254 | (word >> i & 1)
            await ClockCycles(dut.clk, half, rising=False)
            dut.g8.value = 1
            await ClockCycles(dut.clk, half, rising=False)
            if fault == 'high' and i == 2:
                await ClockCycles(dut.clk, 256, rising=False)
                dut.g8.value = 0
                break
            dut.g8.value = 0
            if fault == 'short' and i == 2:
                break
        dut.uio_drv.value = 255
        end = now()
        await ClockCycles(dut.clk, 320, rising=False)
        task.cancel()
        low = [t-end for t in samples]
        log.append(dict(word=word, fault=fault, driven_low=low))
        save(f'held{row}', log)
        if fault:
            assert not low, low[:8]
        else:
            assert low and 8 <= low[0] <= 24, low[:8]
            expected = [low[0]+32*k+t for k in range(8) for t in range(20 if b>>k & 1 else 8)]
            assert low == expected, (low[:28],expected[:28])
        assert not frames and int(dut.sda.value) == 1

    await attempt(request, None)
    for fault, word in [('flip', request ^ (1<<i)) for i in range(n)] + [('short',request),('high',request)]:
        await attempt(word, fault)
        await attempt(request, None)
    dut._log.info('row %d: %d transactions, %d-bit request %x, reply %02x', row,len(log),n,request,b)
