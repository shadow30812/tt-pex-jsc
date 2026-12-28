"""Only timestamp/level pairs cross the boundary into the learner."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from bench.rtl_autonomy import save, watch_host, now
from bench.rtl_clocked import prepare
from host.pex_learn import learn


@cocotb.test()
async def capture(dut):
    pex = await prepare(dut, 'logic_analyzer', 0, 1, [])
    await pex.ewrite(0, 'PINCTRL0', 8)
    dut.g8.value = 1
    await pex.run(0)

    async def send(value, jitter):
        await ClockCycles(dut.clk, 2200)
        for i in range(12):
            n = (1600 if value & (2048>>i) else 4400) + (-1)**i*jitter
            dut.g8.value = 0
            await ClockCycles(dut.clk, n)
            dut.g8.value = 1
            await ClockCycles(dut.clk, 6400-n)

    task = cocotb.start_soon(send(0x9b4, 20))
    raw = []
    while len(raw) < 50:
        count = (await pex.eread(0, 'FIFO_STAT')>>4) & 15
        if count:
            raw += (await pex.pop(0, count))[1]
        assert now() < 110000
    await task
    samples = list(zip(raw[2::2], raw[3::2]))
    fw, div, key, cell = learn(samples)
    assert (key,cell) == (0x9b4,6400)
    await pex.enable(0)
    await pex.load(1, fw.words)
    await pex.configure(1, dict(fw.config,CLKDIV_INT=div))
    await pex.set_owner(0,3)
    await pex.enable(2)
    await pex.run(1)
    cs, pulses = [], []
    cocotb.start_soon(watch_host(dut,cs))

    async def listen():
        while True:
            await FallingEdge(dut.clk)
            if int(dut.uio_oe.value) & 1:
                assert int(dut.sda.value) == 0
                pulses.append(now())

    cocotb.start_soon(listen())
    for value in (0x9b5,0x9b4):
        await send(value, 180)
        await ClockCycles(dut.clk,5000)
        assert len(pulses) == (8*div if value == key else 0), len(pulses)
    assert not cs and pulses[-1]-pulses[0]+1 == len(pulses)
    save('learn',dict(key=key, cell=cell, div=div, width=len(pulses), words=fw.words))
