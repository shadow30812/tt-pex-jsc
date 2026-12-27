"""Decode a B/W stereo pair from transitions on G0."""
import cocotb
from cocotb.triggers import ClockCycles, ValueChange, ReadOnly
from cocotb.utils import get_sim_time
from chip_timing import CLK_PS
from bench.rtl_clocked import prepare
from host.pex_spdif import stereo


@cocotb.test(timeout_time=2, timeout_unit="ms")
@cocotb.parametrize(pair=["bounds", "mixed", "zero"])
async def frame(dut, pair):
    assert CLK_PS == 20346
    samples = {"bounds": (-8388608, 8388607), "mixed": (0x123456, -12345), "zero": (0, 0)}[pair]
    pex = await prepare(dut, "spdif", 1, 1, stereo(*samples))
    edges = []

    async def watch():
        while True:
            await ValueChange(dut.uio_out)
            await ReadOnly()
            edges.append((int(get_sim_time("ps")) // CLK_PS, int(dut.uio_out.value) & 1))

    monitor = cocotb.start_soon(watch())
    await pex.run(0)
    await ClockCycles(dut.clk, 1500)
    monitor.cancel()
    assert int(dut.uio_oe.value) == 1
    start = edges[0][0]
    assert edges[-1] == (start+1024, 1), edges
    assert all((t-start) % 8 == 0 for t, _ in edges)
    for channel, prefix in enumerate(["11101000", "11100100"]):
        levels = [next(v for t, v in reversed(edges) if t <= start+channel*512+i*8)
                  for i in range(64)]
        assert ''.join(map(str, levels[:8])) == prefix
        word = 0
        for i in range(8, 64, 2):
            assert levels[i] != levels[i-1]
            word |= (levels[i] ^ levels[i+1]) << ((i-8)//2)
        assert word.bit_count() % 2 == 0 and (word >> 24) & 7 == 0
        assert word & 0xffffff == samples[channel] & 0xffffff
