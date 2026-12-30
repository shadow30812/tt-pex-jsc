"""Exercise both CAN directions without an SPI operation between requests."""
import cocotb
from cocotb.triggers import FallingEdge

from bench.rtl_autonomy import save, watch_host
from can_exchange_ref import exchange, RESPONSE
from host.pex_can_exchange import images
from test import reset, Pex, R


@cocotb.test(timeout_time=12, timeout_unit='ms')
@cocotb.parametrize(case=['clean', 'full', 'corrupt', 'retry', 'passive', 'busoff', 'recover'])
async def exchange_station(dut, case):
    await reset(dut)
    pex = Pex(dut)
    for engine, fw in enumerate(images(*RESPONSE)):
        await pex.load(engine, fw.words)
        await pex.configure(engine, fw.config)
    await pex.set_owner(0, 3)
    await pex.set_owner(19, 2)
    dut.uio_drv.value = 0xff
    await pex.enable(3)
    await pex.run(0)
    await pex.run(1)
    cs, edges = [], []
    monitor = cocotb.start_soon(watch_host(dut, cs))
    bus = exchange(case)
    level = next(bus)
    previous = None
    t = 0
    while True:
        await FallingEdge(dut.clk)
        tx = int(dut.uio_out.value) & 1 if int(dut.uio_oe.value) & 1 else 1
        dut.uio_drv.value = 0xf7 | ((tx & level) << 3)
        if (tx, level) != previous:
            edges.append([t, tx, level])
            previous = tx, level
        t += 1
        try:
            level = bus.send(tx)
        except StopIteration as end:
            expected, starts = end.value
            break
    monitor.cancel()
    assert not cs
    flags = await pex.read(R.IRQ_FLAGS)
    assert flags == expected, (case, flags, expected)
    expected_rx = [15] if case == 'busoff' else [15, 65535]
    if case in ('full', 'recover'):
        expected_rx *= 2
    count = (await pex.eread(1, 'FIFO_STAT') >> 4) & 15
    assert count == len(expected_rx)
    _, received = await pex.pop(1, count)
    assert received == expected_rx
    save('exchange-'+case, [starts, flags, edges, received])
