"""The peer reacts to the observed acknowledgment, independently of the model."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge
from bench.rtl_autonomy import save, watch_host
from test import reset, Pex
from bridge import Peer


@cocotb.test(timeout_time=30, timeout_unit='ms')
async def bridge_pins(dut):
    root = Path(os.environ['PLACEMENTS'])
    for size in (256,1024,4096):
        name = f'peer-{size}'
        record = json.loads((root/(name+'.json')).read_text())
        await reset(dut)
        host = Pex(dut)
        for e,image in enumerate(record['images']):
            await host.load(e,image['words'])
            await host.configure(e,dict(image['config'],CLKDIV_INT=1))
        await host.enable(3)
        await host.run(1)
        await host.run(0)
        for pin in (14,15,16,17):
            await host.set_owner(pin,2 if pin==17 else 3)
        await ClockCycles(dut.clk,80)
        frames,samples,acks = [],[],[]
        peer = Peer(size)
        monitor = cocotb.start_soon(watch_host(dut,frames))
        assert int(dut.cs_n.value)
        for t in range(len(record['samples'])):
            b,valid,pause = peer.inputs(t)
            dut.uio_drv.value = b
            dut.g8.value = valid
            dut.g9.value = pause
            await RisingEdge(dut.clk)
            out = int(dut.uo_out.value)
            samples.append(out>>3 & 7)
            acks.append(out>>6 & 1)
            peer.update(t,acks[-1])
        monitor.cancel()
        elapsed = peer.check(samples)
        save(name,dict(samples=samples,acks=acks,elapsed=elapsed,management=frames))
        assert not frames
        assert samples == record['samples'] and acks == record['acks']
        assert elapsed == record['elapsed'] and peer.max_wait == record['wait']
        dut._log.info('%s release %d longest wait %d',name,elapsed,peer.max_wait)
