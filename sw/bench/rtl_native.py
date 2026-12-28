"""One data word per frame. Check actual G0 transitions and management silence."""
import cocotb
from cocotb.triggers import Timer, ValueChange
from chip_timing import CLK_PS, FCLK_HZ, tick_divider
from bench.rtl_clocked import prepare
from bench.rtl_autonomy import save, watch_host, now
from bench.stream_pins import check
from regs import pex_regs as R

# tick rate, FIFO word and capture length in ms
CASES = {"adb_command": (200000, 0x2c00, 3), "sirc": (10000, 0x95, 25),
         "dali": (12000, 0xfe80, 19), "rc5": (5625, 0xe544, 32)}


@cocotb.test(timeout_time=40, timeout_unit="ms")
@cocotb.parametrize(name=list(CASES))
async def native(dut, name):
    assert CLK_PS == 20000
    rate, word, duration = CASES[name]
    adb = name == "adb_command"
    pex = await prepare(dut, name, 0 if adb else 1, 1, [] if adb else [word])
    await pex.configure(0, tick_divider(rate))
    if name == "adb_command":
        await pex.write(R.PIN_OD, 1)
        # Stall on PULL with the latch high before assigning an open-drain pad.
        await pex.run(0)
        await Timer(20, unit="us")
    edges, cs = [], []

    async def observe():
        while True:
            await ValueChange(dut.sda)
            level = int(dut.sda.value)
            assert int(dut.uio_oe.value) == (1-level if name == "adb_command" else 1)
            edges.append((now(), level))

    capture = cocotb.start_soon(observe())
    if adb:
        await pex.set_owner(0, 2)
        assert int(dut.sda.value) and not edges
        await pex.push(0, [word])
    else:
        await pex.run(0)
    monitor = cocotb.start_soon(watch_host(dut, cs))
    await Timer(duration, unit="ms")
    monitor.cancel()
    capture.cancel()
    assert not cs
    if name == "adb_command":
        assert len(edges) == 20
        spans = [(b[0]-a[0]) for a, b in zip(edges, edges[1:])]
        assert spans[:2] == [40000, 3500] and spans[-1] == 3250, spans
        bits = ""
        for low, high in zip(spans[2:-1:2], spans[3::2]):
            assert low + high == 5000 and low in (1750, 3250)
            bits += "1" if low == 1750 else "0"
        assert bits == "00101100"
    else:
        check(name, edges, FCLK_HZ, now())
    save(name, edges)
