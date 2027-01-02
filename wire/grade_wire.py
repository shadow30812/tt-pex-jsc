"""SRAM and gate replay of a generated pair against the declaration peer."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, with_timeout
from judge import setup, transaction, watch_host, measure_low, StretchMaster, now
from peer import requests


@cocotb.test(timeout_time=10, timeout_unit='ms')
async def grade(dut):
    out = Path(os.environ['PEX_CAPTURES'])
    spec = json.loads(Path(os.environ['DECLARATION']).read_text())
    budget = json.loads((Path(os.environ['ANSWER']).parent/'report.json').read_text())['bound_cycles']
    report = dict(spec=spec, management=[], rows=[])
    await setup(dut,report)
    lows, events = [], []
    active = None
    gate = os.getenv('GATES') == 'yes'

    async def monitor():
        if not gate:
            engine = dut.user_project.g_eng[1].u_eng
        while True:
            await FallingEdge(dut.clk)
            t = now()
            if not gate:
                for strobe,word in [('tx_pop','tx_dout'),('chain_push','chain_data')]:
                    if int(getattr(engine,strobe).value):
                        events.append([t+1,strobe,int(getattr(engine,word).value)])
            pad = int(dut.uo_out.value) >> 2
            if active is None:
                assert pad == 0
            else:
                v = active.step(t,pad)
                dut.g8.value = v & 1
                dut.g9.value = v >> 1 & 1
                dut.g10.value = v >> 2

    tasks = [cocotb.start_soon(c) for c in (
        watch_host(dut,report['management']), measure_low(dut,lows), monitor())]
    await ClockCycles(dut.clk,1500)
    master = StretchMaster(sda=dut.sda,sda_o=dut.sda_dev,scl=dut.scl,
                           scl_o=dut.scl_dev,speed=400000)
    for i,device in enumerate(requests(spec)):
        active = device
        row = dict(selector=device.channel,expected=device.expected)
        await with_timeout(transaction(dut,master,row,lows),250,'us')
        device.finish(row['observed'])
        row['edges'] = device.edges
        report['rows'].append(row)
        assert row['A'] < device.edges[0][0] < row['A']+row['scl_low']
        if not gate:
            three = events[3*i:]
            assert [e[1:] for e in three] == [['tx_pop',device.channel],
                ['tx_pop',65535],['chain_push',device.expected << 8]]
            assert row['A'] < three[1][0] < device.edges[0][0]
            assert device.edges[-1][0] <= three[2][0] <= row['A']+budget
        active = None
    await ClockCycles(dut.clk,1500)
    assert not report['management']
    for task in tasks:
        task.cancel()
    if not gate:
        assert len(events)==18
        (out/'witness.json').write_text(json.dumps(events)+'\n')
    (out/'result.json').write_text(json.dumps(report)+'\n')
