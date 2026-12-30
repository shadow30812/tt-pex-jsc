"""Independent bit-level scoreboard for the field compiler."""
import json
import random

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge
import pexasm
from partition import HERE, compile_pair
from test import reset, Pex
from bench.rtl_autonomy import now, save, watch_host


def expected(spec, inputs):
    bits = []
    values = iter(inputs)
    for field in spec['fields']:
        value = next(values) if 'input' in field else field['value']
        bits.extend((value >> bit) & 1 for bit in reversed(range(field['bits'])))
    if spec.get('checksum') == 'crc16-ccitt':
        crc = 65535
        for b in bits:
            flip = (crc >> 15) ^ b
            crc = ((crc << 1) & 65535) ^ (0x1021 if flip else 0)
        bits.extend(int(c) for c in f'{crc:016b}')
    return bits


@cocotb.test(timeout_time=8, timeout_unit='ms')
@cocotb.parametrize(name=['fields', 'fields-short', 'fields-long'])
async def check_frame(dut, name):
    spec = json.loads((HERE/'examples'/f'{name}.json').read_text())
    pair, plan = compile_pair(spec)
    count = sum('input' in f for f in spec['fields'])
    rng = random.Random(70)
    records = []
    for words in ([0]*count, [65535]*count, [rng.randrange(65536) for _ in range(count)]):
        await reset(dut)
        pex = Pex(dut)
        for e, src in enumerate(pair):
            fw = pexasm.assemble(src)
            await pex.load(e, fw.words)
            await pex.configure(e, dict(fw.config, CLKDIV_INT=1))
        if words:
            await pex.push(0, words)
        await pex.enable(3)
        await pex.run(1)
        await pex.run(0)
        for pin in [14, 15, 16]:
            await pex.set_owner(pin, 3)
        await ClockCycles(dut.clk, 80)
        frames, actual, edges = [], [], []
        watch = cocotb.start_soon(watch_host(dut, frames))
        assert int(dut.g15.value) and not int(dut.g14.value)
        start = now()
        dut.g8.value = 1
        prev, seen = 0, False
        for _ in range(plan['bound_cycles']+5):
            await RisingEdge(dut.clk)
            clk, cs = int(dut.g14.value), int(dut.g15.value)
            if not cs:
                seen = True
            if clk and not prev:
                assert not cs
                actual.append(int(dut.g16.value))
                edges.append(now()-start)
            prev = clk
            if seen and cs:
                break
        elapsed = now()-start
        watch.cancel()
        assert seen and cs and not frames and elapsed <= plan['bound_cycles'], (elapsed,plan)
        assert actual == expected(spec, words), (actual, words, plan)
        pos = 0
        for f, bound in zip(spec['fields'], plan['field_cycles']):
            pos += f['bits']
            assert edges[pos-1] <= bound
        assert max((b-a for a,b in zip(edges,edges[1:])),default=0) == plan['max_edge_spacing']
        records.append([words, actual, edges, elapsed])
    save(name, [plan, records])
