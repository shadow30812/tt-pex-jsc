"""Run eight firmware-only examples over the SPI bridge at 50 MHz or the archived 48 MHz clock."""
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import Event, First, ReadOnly, Timer, ValueChange, FallingEdge
from cocotb.utils import get_sim_time
from chip_timing import CLK_PS
from test import Pex, R, reset
from host.pex_examples import EXAMPLES, EXAMPLES_48, FRACTIONS_50, OPEN_DRAIN, swd_idcode
from bench.example_pins import check

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from helpers import firmware


def delay(cycles):
    return Timer(cycles * CLK_PS, unit='ps')


async def capture(dut, od, mask, edges, stop):
    while not stop.is_set():
        await ReadOnly()
        oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
        assert not oe & ~mask
        if od:
            assert not out & 1
        value = (out & oe & mask) | (int(od) & ~oe)
        if not edges or value != edges[-1][1]:
            edges.append((int(get_sim_time(unit='ps')) // CLK_PS, value))
        await First(stop.wait(), ValueChange(dut.uio_out), ValueChange(dut.uio_oe))


async def responder(dut, name, div):
    await FallingEdge(dut.sda)
    # Presence begins 30 us after reset release. A CEC follower extends
    # the ACK slot from 0.3 to 1.5 ms after its falling edge.
    start, width = (106,24) if name == 'onewire' else (264,12)
    await delay(start*div)
    dut.sda_dev.value = 0
    await delay(width*div)
    dut.sda_dev.value = 1


async def swd_target(dut):
    # Respond only during turnaround and target ownership, one bit per clock.
    for _ in range(145):
        await cocotb.triggers.RisingEdge(dut.scl)
    reply = [1, 0, 0] + [(0x2ba01477 >> i) & 1 for i in range(32)]
    reply.append(sum(reply[3:]) % 2)
    for bit in reply:
        await FallingEdge(dut.scl)
        assert int(dut.uio_oe.value) == 2
        dut.sda_dev.value = bit
    await FallingEdge(dut.scl)
    dut.sda_dev.value = 1


@cocotb.test(timeout_time=110, timeout_unit='ms')
@cocotb.parametrize(name=list(EXAMPLES))
async def demo(dut, name):
    assert CLK_PS in (20000, 20832)
    await reset(dut)
    pex = Pex(dut)
    div, count, words = (EXAMPLES if CLK_PS == 20000 else EXAMPLES_48)[name]
    frac = FRACTIONS_50.get(name, 0) if CLK_PS == 20000 else 0
    od = name in OPEN_DRAIN
    fw = firmware(name)
    await pex.load(0, fw.words)
    await pex.configure(0, dict(fw.config, CLKDIV_INT=div, CLKDIV_FRAC=frac))
    await pex.enable(1)
    if od:
        await pex.write(R.PIN_OD, 1)
        await pex.run(0)
        await delay(3*div)
    for i in range(count):
        await pex.set_owner(i, 2)
    edges = []
    stop = Event()
    monitor = cocotb.start_soon(capture(dut, od, (1 << count)-1, edges, stop))
    if od:
        peer = cocotb.start_soon(responder(dut, name, div))
    if name == 'swd':
        peer = cocotb.start_soon(swd_target(dut))
    await pex.push(0, list(words))
    if not od:
        await pex.run(0)
    ticks = dict(cec=500, onewire=500, dmx512=280, lin=300, i2s=280,
                 swd=800, dshot=275, mdio=400)
    await delay((ticks[name] * (256*div + frac) + 255) // 256 + 20)
    stop.set()
    await monitor
    if od:
        await peer
        assert (await pex.read(R.IRQ_FLAGS)) & 3 == 1
    if name == 'swd':
        await peer
        _, samples = await pex.pop(0, 4)
        assert swd_idcode(samples) == 0x2ba01477
    if name == 'onewire':
        assert len(edges) == 35
    check(name, edges, div + frac/256)
