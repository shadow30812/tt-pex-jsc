"""Exercise an unchanged host learner from actual timestamp captures on the simulated pins."""
import cocotb
from cocotb.triggers import FallingEdge, Timer, ValueChange, ReadOnly
from chip_timing import CLK_PS
from bench.rtl_autonomy import now, save, watch_host
from bench.rtl_clocked import prepare
from host.pex_learn import learn
from check_unknown import challenge, pulses, RTL_CASES


async def delay(n):
    await Timer(n * CLK_PS, unit='ps')


async def send(dut, index, trial):
    await FallingEdge(dut.clk)
    await delay(3000)
    starts = []
    for low, period in pulses(index, trial):
        starts.append(now())
        dut.g8.value = 0
        await delay(low)
        dut.g8.value = 1
        await delay(period - low)
    return starts


@cocotb.test(timeout_time=15, timeout_unit='ms')
@cocotb.parametrize(index=list(range(RTL_CASES + 1)))
async def unknown(dut, index):
    assert CLK_PS == 20000
    spec = challenge(index)
    pex = await prepare(dut, 'logic_analyzer', 0, 1, [])
    await pex.ewrite(0, 'PINCTRL0', 8)
    dut.g8.value = 1
    await pex.run(0)
    ambiguous = index == RTL_CASES
    trial = 3 if ambiguous else 0
    task = cocotb.start_soon(send(dut, index, trial))
    start = now()
    raw = []
    while len(raw) < 2 + 4 * spec['width']:
        count = (await pex.eread(0, 'FIFO_STAT') >> 4) & 15
        if count:
            raw += (await pex.pop(0, count))[1]
        assert now() - start < 150000, (index, raw)
    await task
    assert len(raw) == 2 + 4 * spec['width'] and raw[1] & 1
    samples = list(zip(raw[2::2], raw[3::2]))
    spec_edges = list(pulses(index, trial))
    for i, (low, cell) in enumerate(spec_edges):
        assert (samples[2*i+1][0] - samples[2*i][0]) % 65536 == low
        if i:
            assert (samples[2*i][0] - samples[2*i-2][0]) % 65536 == cell
    record = dict(index=index, samples=samples, ambiguous=ambiguous)
    name = f'unknown-{index:02}'
    if ambiguous:
        try:
            learn(samples)
        except ValueError as e:
            save(name, dict(record, rejection=str(e)))
            return
        raise AssertionError('single-width training was accepted')
    fw, div, key, cell = learn(samples)
    assert (key, cell) == (spec['key'], spec['cell'])
    await pex.enable(0)
    await pex.load(1, fw.words)
    await pex.configure(1, dict(fw.config, CLKDIV_INT=div))
    await pex.set_owner(0, 3)
    await pex.enable(2)
    await pex.run(1)
    cs, edges = [], []

    async def listen():
        while True:
            await ValueChange(dut.uio_oe)
            await ReadOnly()
            oe = int(dut.uio_oe.value)
            assert oe in (0, 1) and int(dut.sda.value) == 1-oe
            edges.append([now(), oe])

    assert int(dut.uio_oe.value) == 0 and int(dut.cs_n.value) == 1
    host = cocotb.start_soon(watch_host(dut, cs))
    listener = cocotb.start_soon(listen())
    for trial in (1, 2):
        starts = await send(dut, index, trial)
        await delay(7000)
        if trial == 1:
            assert not edges, (index, edges)
    host.cancel()
    listener.cancel()
    assert not cs and [e[1] for e in edges] == [1, 0], (index, cs, edges)
    assert starts[-1] < edges[0][0] and edges[1][0] - edges[0][0] == div * 8
    save(name, dict(record, key=key, cell=cell, div=div, words=fw.words,
                    host_frames=len(cs), reply_after_last_fall=[t-starts[-1] for t, _ in edges]))
