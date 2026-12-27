"""Timed pad checks on the 50 MHz chip."""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge
from bench.rtl_field import output, now
from bench.rtl_clocked import firmware
from test import reset, Pex
from host.pex_dcc import packet


@cocotb.test(timeout_time=15, timeout_unit="ms")
@cocotb.parametrize(frame=["idle", "speed"])
async def dcc(dut, frame):
    addr, command = (255, 0) if frame == "idle" else (3, 0x65)
    edges = await output(dut, "dcc", 1, 100, packet(addr, command), 460000)
    assert len(edges) == 89, edges
    bits = []
    for i in range(0, 88, 2):
        (a, h), (b, l), (c, _) = edges[i:i+3]
        assert (h, l) == (1, 0)
        assert b-a == c-b and b-a in (2900, 5000), (i, b-a, c-b)
        bits.append(int(b-a == 2900))
    assert bits[:16] == [1]*16 and bits[-1] == 1
    assert bits[16:43:9] == [0]*3
    values = [int(''.join(map(str, bits[i:i+8])), 2) for i in (17, 26, 35)]
    assert values == [addr, command, addr ^ command]


@cocotb.test(timeout_time=3, timeout_unit="ms")
@cocotb.parametrize(case=["idle", "release1", "release9", "sda", "scl", "mid"])
async def clear(dut, case):
    await reset(dut)
    pex = Pex(dut)
    image = firmware("i2c_clear")
    assert len(image.words) <= 64
    await pex.load(0, image.words)
    await pex.configure(0, dict(image.config, CLKDIV_INT=50, TMR_RELOAD0=5000))
    await pex.write(0x18, 3)
    await pex.enable(1)
    await pex.run(0)
    for pin in (0, 1):
        await pex.set_owner(pin, 2)
    dut.uio_drv.value = 0xff if case == "idle" else 0xfd if case == "scl" else 0xfe
    rises, stops = [], []

    async def target():
        while True:
            await FallingEdge(dut.scl)
            t = now()
            if case == "mid":
                dut.uio_drv.value = 0xfc
            if case == f"release{len(rises)+1}":
                dut.uio_drv.value = 0xff
            await RisingEdge(dut.scl)
            assert now()-t >= 250
            rises.append(now())

    async def stop():
        while True:
            await RisingEdge(dut.sda)
            if int(dut.scl.value):
                stops.append(now())

    await ClockCycles(dut.clk, 10)
    tasks = [cocotb.start_soon(f()) for f in (target, stop)]
    await pex.push(0, [1])
    await ClockCycles(dut.clk, 15000)
    flags = await pex.read(0x05)
    for task in tasks:
        task.cancel()
    assert not int(dut.uio_oe.value) & 3
    assert flags & 15 == {"sda": 4, "scl": 8, "mid": 8}.get(case, 0)
    assert len(rises) == {"sda": 9, "release1": 2, "release9": 10}.get(case, 0)
    assert len(stops) == int(case.startswith("release"))
    if stops:
        assert stops[0]-rises[-1] >= 200
