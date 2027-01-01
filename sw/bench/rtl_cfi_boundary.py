"""Exercise the last admissible byte, overrun and recovery on both CFI images."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge
from bench.rtl_autonomy import watch_host, save
from bench.rtl_partition import StretchMaster, measure_low
from test import Pex, reset, R
import pexasm
from partition import compile_pair


@cocotb.test(timeout_time=40, timeout_unit='ms')
@cocotb.parametrize(budget=[121050, 125000])
async def boundary(dut, budget):
    sources, report = compile_pair(dict(transaction='i2c-cfi', window_bits=5,
                                         spi_divider=100, deadline_cycles=budget))
    await reset(dut)
    host = Pex(dut)
    for e, src in enumerate(sources):
        fw = pexasm.assemble(src)
        await host.load(e, fw.words)
        await host.configure(e, dict(fw.config, CLKDIV_INT=report['dividers'][e]))
    await host.write(R.PIN_OD, 3)
    await host.write(R.PIN_FILT0, 15)
    await host.push(0, [0x52])
    await host.enable(3)
    await host.run(1)
    await host.run(0)
    for pin in (14, 15, 17, 0, 1):
        await host.set_owner(pin, 3 if pin > 1 else 2)
    await ClockCycles(dut.clk, 1500)
    master = StretchMaster(sda=dut.sda, sda_o=dut.sda_dev,
                           scl=dut.scl, scl_o=dut.scl_dev, speed=25000)
    frames, lows, selects, rows = [], [], [], []
    monitors = [cocotb.start_soon(watch_host(dut, frames)),
                cocotb.start_soon(measure_low(dut, lows))]

    async def count_selects():
        while True:
            await FallingEdge(dut.g15)
            selects.append(len(lows))

    async def flash(data):
        await FallingEdge(dut.g15)
        opcode = 0
        for _ in range(8):
            await RisingEdge(dut.g14)
            assert not int(dut.g15.value)
            opcode = opcode * 2 + int(dut.uo_out.value[6])
        assert opcode == 0x9f
        for byte in data:
            for bit in reversed(range(8)):
                await FallingEdge(dut.g14)
                dut.g9.value = byte >> bit & 1
                await RisingEdge(dut.g14)
                assert not int(dut.g15.value)
        await RisingEdge(dut.g15)

    monitors.append(cocotb.start_soon(count_selects()))
    for offset in (31, 32, 0):
        await master.send_start()
        assert not await master.send_byte(0xa4)
        assert not await master.send_byte(offset)
        await master.send_start()
        before = len(selects)
        data = bytes((i * 37 + 0x63) % 256 for i in range(offset + 1))
        task = cocotb.start_soon(flash(data)) if offset < 32 else None
        assert not await master.send_byte(0xa5)
        first = len(lows)
        value = await master.recv_byte(True)
        assert len(lows) == first + 9
        stretch = lows[first]
        assert stretch <= report['bound_cycles'] <= budget
        await master.send_stop()
        if task is not None:
            await task
        assert value == (data[-1] if task is not None else 255)
        assert len(selects) - before == int(offset < 32)
        rows.append(dict(offset=offset, value=value, scl_low=stretch, selects=len(selects)-before))
    assert not frames
    for monitor in monitors:
        monitor.cancel()
    save('cfi-' + report['placement'], dict(report=report, rows=rows, management=frames))
