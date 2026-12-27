"""HDQ8 simulated gauge. Check actual G0 pulse widths and drive only the reply."""
import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer, ClockCycles
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare
from bench.rtl_autonomy import save, now, watch_host


@cocotb.test(timeout_time=28, timeout_unit='ms')
async def gauge(dut):
    assert CLK_PS == 20000
    pex = await prepare(dut, 'hdq_read', 1, 250, [])
    await pex.run(0)
    results = []
    # An absent gauge, truncated packet and stuck final bit each precede a
    # clean transaction on the same engine, without reset or another load.
    for address, value, delay, period, count in [
        (0x35, 0, 320, 200, 0), (0x26, 0xa5, 190, 190, 8),
        (0x06, 0x53, 230, 220, 3), (0x7f, 0x5a, 320, 250, 8),
        (0x02, 0, 200, 200, -1), (0, 0xff, 230, 200, 8)
    ]:
        await pex.push(0, [address])
        frames = []
        monitor = cocotb.start_soon(watch_host(dut, frames))
        falling, widths = [], []
        for i in range(9):
            await FallingEdge(dut.sda)
            falling.append(now())
            await RisingEdge(dut.sda)
            widths.append(now()-falling[-1])
        assert widths[0] == 220*50 and falling[1]-falling[0] == 275*50
        assert all(b-a == 200*50 for a,b in zip(falling[1:], falling[2:]))
        assert all(w in (40*50, 120*50) for w in widths[1:])
        assert sum(int(w == 40*50)<<i for i,w in enumerate(widths[1:])) == address
        await Timer(delay-120, unit='us')
        assert now()-falling[-1] == delay*50
        for i in range(8 if count < 0 else count):
            assert not int(dut.uio_oe.value)
            dut.uio_drv.value = 0xfe
            low = 32 if value >> i & 1 else 100
            if count == -1 and i == 7:
                low = 420
            await Timer(low, unit='us')
            assert not int(dut.uio_oe.value)
            dut.uio_drv.value = 0xff
            if low < period:
                await Timer(period-low, unit='us')
        await ClockCycles(dut.clk, 22000)
        monitor.cancel()
        assert not frames and int(dut.sda.value) == 1
        assert (await pex.eread(0, 'FIFO_STAT') >> 4) & 15 == 1
        _, words = await pex.pop(0, 1)
        assert words == [value << 8 if count == 8 else 0xffff], words
        results.append(dict(address=address, lows=widths, delay_us=delay, period_us=period,
                            reply_bits=count, word=words[0], host_frames=frames))
        dut._log.info('HDQ %02x -> %04x', address, words[0])
    save('hdq', results)
