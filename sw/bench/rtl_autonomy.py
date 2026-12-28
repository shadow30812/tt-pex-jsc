"""Measure throughput and overload entirely at external pins, including host CS."""
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, ReadOnly, Timer
from cocotb.utils import get_sim_time
from chip_timing import CLK_PS
from test_pairs import begin, start_engines, R, UART_RX, UART_RX_CFG, SPI_CTRL_M0, SPI_CTRL_CFG

BIT = 40  # 1.25 Mbaud at 50 MHz


def now():
    return int(get_sim_time('ps')) // CLK_PS


async def uart(dut, data, bad=-1):
    for i, value in enumerate(data):
        for b in [0, *[(value >> k) & 1 for k in range(8)], int(i != bad)]:
            dut.g8.value = b
            await Timer(BIT * CLK_PS, unit="ps")
    dut.g8.value = 1


async def watch_host(dut, frames):
    while True:
        await FallingEdge(dut.cs_n)
        frames.append(now())


async def sink(dut, edges):
    while True:
        await RisingEdge(dut.g14)
        await ReadOnly()
        assert int(dut.g16.value) == 0
        edges.append((now(), int(dut.g15.value)))


def unpack(edges):
    assert len(edges) % 8 == 0
    return bytes(sum(b << (7-k) for k, (_, b) in enumerate(edges[i:i+8]))
                 for i in range(0, len(edges), 8))


def save(name, result):
    folder = Path(os.environ['PEX_CAPTURES'])
    folder.mkdir(exist_ok=True, parents=True)
    (folder / (name+'.json')).write_text(json.dumps(result, indent=2)+'\n')


@cocotb.test(timeout_time=6, timeout_unit='ms')
@cocotb.parametrize(div=[12, 13, 25])
async def bridge(dut, div):
    assert CLK_PS == 20000
    pex = await begin(dut)
    dut.g8.value = 1
    dut.g9.value = 0
    await pex.load(0, UART_RX)
    await pex.configure(0, dict(UART_RX_CFG, CLKDIV_INT=5, SHIFTCTRL=UART_RX_CFG['SHIFTCTRL'] | 1<<14))
    await pex.load(1, SPI_CTRL_M0)
    await pex.configure(1, dict(SPI_CTRL_CFG, CLKDIV_INT=div, SHIFTCTRL=SPI_CTRL_CFG['SHIFTCTRL'] & ~(1<<8),
                                PINCTRL0=(1<<10) | (15<<5) | 9, PINCTRL1=14<<8))
    await pex.write(R.GPIO_OUT_HI, 1)
    await pex.write(R.GPIO_OE_HI, 1)
    await start_engines(pex, [(14, 3), (15, 3), (16, 1)])
    await pex.write(R.GPIO_OUT_HI, 0)
    edges, frames = [], []
    cocotb.start_soon(watch_host(dut, frames))
    cocotb.start_soon(sink(dut, edges))
    await ClockCycles(dut.clk, 100)
    sizes = {12: [1, 16, 256], 13: [96, 128], 25: [8, 9, 10, 11, 32]}[div]
    results = []
    trials = [(size, 0) for size in sizes]
    if div == 25:
        trials.extend((11, 5) for _ in range(4))
    for size, advance in trials:
        sent = bytes((i*73+35) & 255 for i in range(size))
        edges.clear()
        if advance:
            await ClockCycles(dut.clk, advance)
        await FallingEdge(dut.clk)
        start = now()
        await uart(dut, sent)
        await ClockCycles(dut.clk, 8*32*div + 1000)
        got = unpack(edges)
        prefix = next((i for i, (a,b) in enumerate(zip(sent, got)) if a != b), min(len(sent),len(got)))
        latency = [t-start-400*i for i,(t,b) in enumerate(edges[::8][:prefix])]
        assert all(edges[i][0]-edges[i-1][0] == 4*div for i in range(1,len(edges)) if i%8)
        # Pin-level regression vectors. Overload is deliberately lossy.
        if div == 25 and size > 8:
            assert 8 <= prefix <= 10 and len(got) == {9: 9, 10: 10, 11: 10, 32: 21}[size]
        elif div == 13 and size == 128:
            assert (prefix, len(got)) == (105, 127)
        else:
            assert got == sent
        if 32*div < 400:
            # A nonempty queue drains before the next UART commit. The next
            # OUT can start on any of the divider's free-running ticks.
            assert max(latency)-min(latency) < div
        else:
            assert latency == [latency[0]+i*(32*div-400) for i in range(prefix)]
        result = dict(size=size, received=len(got), prefix=prefix, first=latency[0],
                      last=latency[-1], sent=sent.hex(), got=got.hex(), start=start, edges=edges.copy())
        edges.clear()
        await FallingEdge(dut.clk)
        await uart(dut, b'\x5a')
        await ClockCycles(dut.clk, 32*div+500)
        assert unpack(edges) == b'\x5a' and not frames
        result['probe'] = unpack(edges).hex()
        dut._log.info("div=%d burst=%d bytes=%d prefix=%d delay=%d..%d", div, size, len(got), prefix, latency[0], latency[-1])
        results.append(result)
    save(f'bridge-{div}', dict(host_frames=frames, results=results))


@cocotb.test(timeout_time=5, timeout_unit='ms')
async def display(dut):
    from bench.rtl_clocked import firmware
    assert CLK_PS == 20000
    pex = await begin(dut)
    dut.g8.value = 1
    for engine, (name, div) in enumerate([("uart_checked", 5), ("uart_display", 4)]):
        code = firmware(name)
        assert len(code.words) <= 64
        await pex.load(engine, code.words)
        await pex.configure(engine, dict(code.config, CLKDIV_INT=div))
    await start_engines(pex, [(0, 3), (1, 3), (2, 3)])
    # The normal asynchronous host can complete CTRL.en on either side of
    # a sampling edge. Align both free-running dividers after setup. This
    # single frame starts at a falling edge + 7 ns and uses 100 ns halves.
    from pexhost import Pex
    await FallingEdge(dut.clk)
    await Pex(dut, half_ns=100).write(R.CTRL, (1 << 10) | 3)
    frames, bits, writes, starts = [], [], [], []

    async def receiver():
        while True:
            await RisingEdge(dut.scl)
            await ReadOnly()
            assert int(dut.g2.value) == 0
            bits.append((now(), int(dut.sda.value)))

    async def latch():
        while True:
            await RisingEdge(dut.g2)
            await ReadOnly()
            assert len(bits) == 16 and not int(dut.scl.value)
            assert all(b[0]-a[0] == 16 for a,b in zip(bits, bits[1:]))
            writes.append([now(), int(''.join(str(b) for _,b in bits), 2)])
            bits.clear()

    watch = cocotb.start_soon(watch_host(dut, frames))
    cocotb.start_soon(receiver())
    cocotb.start_soon(latch())
    await ClockCycles(dut.clk, 50)
    for base in range(0, 256, 32):
        await FallingEdge(dut.clk)
        start = now()
        starts.extend(start+400*i for i in range(32))
        await uart(dut, range(base, base+32))
        await ClockCycles(dut.clk, 600)
        assert len(writes) == base+32
        await FallingEdge(dut.clk)
        await uart(dut, [base ^ 0xff], bad=0)
        await ClockCycles(dut.clk, 601)
        assert len(writes) == base+32 and not bits
    await FallingEdge(dut.clk)
    starts.append(now())
    await uart(dut, [0x5a])
    await ClockCycles(dut.clk, 600)
    watch.cancel()
    assert not frames and not bits
    assert [w for t,w in writes] == [0x100+i for i in range(256)] + [0x15a]
    delays = [t-s for (t,w),s in zip(writes, starts)]
    assert min(delays) >= 660 and max(delays) <= 672
    assert await pex.read(R.IRQ_FLAGS) & 1
    dut._log.info("LOAD latency %d..%d cycles", min(delays), max(delays))
    save("display", dict(host_frames=frames, invalid=8, starts=starts, writes=writes))
