"""Bidirectional transactions with external digital peers on resolved pads."""
import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, ClockCycles, Timer
from bench.rtl_clocked import prepare
from bench.rtl_autonomy import now, save, watch_host


@cocotb.test(timeout_time=2, timeout_unit='ms')
async def joy(dut):
    pex = await prepare(dut, 'joy_poll', 1, 5, [])
    await pex.run(0)
    rows = []
    for n in (0,32,19,32):
        await pex.push(0,[1])
        cs, edges, widths = [], [], []
        monitor = cocotb.start_soon(watch_host(dut,cs))
        for _ in range(9):
            await FallingEdge(dut.sda)
            edges.append(now())
            await RisingEdge(dut.sda)
            widths.append(now()-edges[-1])
        assert widths == [150]*7+[50]*2
        assert [t-edges[0] for t in edges] == list(range(0,1800,200))
        await Timer(2400, unit='ns')
        data = 0x8123fe57
        for i in range(n + (n==32)):
            assert not int(dut.uio_oe.value)
            low = 2 if i == 32 else 1 if data>>(31-i)&1 else 3
            dut.sda_dev.value = 0
            await Timer(low,unit='us')
            dut.sda_dev.value = 1
            await Timer(4-low,unit='us')
        await ClockCycles(dut.clk,800)
        monitor.cancel()
        assert not cs
        count = (await pex.eread(0,'FIFO_STAT')>>4)&15
        expected = [0x8123,0xfe57,0] if n==32 else ([0x8123] if n else []) + [65535]
        assert count == len(expected), (n,count)
        _, words = await pex.pop(0,count)
        assert words == expected, words
        rows.append([widths,words])
    save('joy',rows)


@cocotb.test(timeout_time=2, timeout_unit='ms')
async def sht(dut):
    pex = await prepare(dut,'sht_status',2,50,[])
    await pex.run(0)
    rows = []
    for status in (None, 0x41, 0x02):
        await pex.push(0,[1])
        cs = []
        monitor = cocotb.start_soon(watch_host(dut,cs))
        await FallingEdge(dut.sda)
        assert int(dut.scl.value)
        await FallingEdge(dut.scl)
        await RisingEdge(dut.scl)
        await RisingEdge(dut.sda)
        assert int(dut.scl.value)
        await FallingEdge(dut.scl)
        cmd = 0
        for _ in range(8):
            await RisingEdge(dut.scl)
            cmd = 2*cmd + int(dut.sda.value)
            await FallingEdge(dut.scl)
        assert cmd == 7
        dut.sda_dev.value = int(status is None)
        await RisingEdge(dut.scl)
        assert int(dut.uio_oe.value)==2
        await FallingEdge(dut.scl)
        if status is not None:
            for i in reversed(range(8)):
                dut.sda_dev.value = status>>i & 1
                await RisingEdge(dut.scl)
                assert int(dut.uio_oe.value)==2
                await FallingEdge(dut.scl)
            dut.sda_dev.value = 1
            await RisingEdge(dut.scl)
            assert int(dut.sda.value)
            await FallingEdge(dut.scl)
        await ClockCycles(dut.clk,400)
        monitor.cancel()
        assert not cs
        _, result = await pex.pop(0,1)
        assert result == [65535 if status is None else status], result
        rows.append([cmd,result])
    save('sht',rows)
