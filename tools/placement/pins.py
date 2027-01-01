"""Clock the exact assembled images, observing every cycle after launch."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge
from bench.rtl_autonomy import save, watch_host
from test import reset, Pex
from compare import decode


@cocotb.test(timeout_time=30, timeout_unit='ms')
async def compare_pins(dut):
    root = Path(os.environ['PLACEMENTS'])
    for case in json.loads((root/'summary.json').read_text()):
        if 'refused' in case:
            continue
        name = case['name']
        record = json.loads((root/(name+'.json')).read_text())
        await reset(dut)
        host = Pex(dut)
        for e, image in enumerate(record['images']):
            if image:
                await host.load(e, image['words'])
                await host.configure(e, dict(image['config'], CLKDIV_INT=1))
        await host.enable(3 if record['images'][0] else 2)
        await host.run(1)
        if record['images'][0]:
            await host.run(0)
        for pin in (14,15,16):
            await host.set_owner(pin,3)
        await ClockCycles(dut.clk,80)
        frames, samples = [], []
        monitor = cocotb.start_soon(watch_host(dut,frames))
        assert int(dut.cs_n.value)
        if 'seed' in case:
            dut.ui_hi.value = case['seed'] << 1
        dut.g8.value = 1
        for tick in range(len(record['samples'])):
            if case.get('pause') and tick in (160,160+case['pause']):
                dut.g9.value = int(tick == 160)
            await RisingEdge(dut.clk)
            samples.append(int(dut.uo_out.value) >> 3 & 7)
        monitor.cancel()
        elapsed = decode(samples,bytes.fromhex(case['payload']))
        save(name,dict(samples=samples,elapsed=elapsed,management=frames))
        dut._log.info('%s release %d model %d',name,elapsed,case['elapsed'])
        assert not frames
        assert samples == record["samples"]
        assert (elapsed <= case['deadline']) == case['within']
        if 'plan' in case:
            assert elapsed <= case['plan']['bound_cycles']
