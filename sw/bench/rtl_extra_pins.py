"""Drive the JTAG TAP and PS/2 keyboard models through the chip pads."""
import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, Timer
from chip_timing import FCLK_HZ
from test import _codec_bench, _pop_n, R


@cocotb.test(timeout_time=5, timeout_unit="ms")
@cocotb.parametrize(recover=[False, True])
async def keyboard(dut, recover):
    pex, _, _ = await _codec_bench(dut)
    from helpers import firmware
    from ps2_ref import frame, decode_frame
    fw = firmware("ps2_rx_resync" if recover else "ps2_rx")
    dut.g8.value = dut.g9.value = 1
    await pex.load(0, fw.words)
    cfg = dict(fw.config, CLKDIV_INT=1)
    if recover:
        cfg["TMR_PRESCALE"] = round(FCLK_HZ / 1e6) - 1
    await pex.configure(0, cfg)
    await pex.enable(1)
    await pex.run(0)

    async def send(bits, half):
        for bit in bits:
            await Timer(10, unit="us")
            dut.g9.value = bit
            await Timer(half - 10, unit="us")
            dut.g8.value = 0
            await Timer(half, unit="us")
            dut.g8.value = 1

    if recover:
        await send(frame(0xAB)[:5], 30)
        dut.g9.value = 1
        await Timer(1100, unit="us")
        assert await pex.read(R.IRQ_FLAGS) & 1
    await send(frame(0x1C), 30)
    await send(frame(0xF0), 50)
    words = await _pop_n(pex, 0, 2)
    assert [decode_frame([(w >> i) & 1 for i in range(5, 16)]) for w in words] == [0x1C, 0xF0]


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def jtag_idcode(dut):
    pex, _, _ = await _codec_bench(dut)
    from helpers import firmware
    from jtag_ref import Chain
    fw = firmware("jtag")
    await pex.load(0, fw.words)
    await pex.configure(0, dict(fw.config, CLKDIV_INT=1))
    for pin in (13, 14, 15):
        await pex.set_owner(pin, 2)
    await pex.enable(1)
    ident = 0x4BA00477
    tap = Chain(ident)
    sampled = []

    async def cable():
        while True:
            await FallingEdge(dut.clk)
            pins = int(dut.uo_out.value) >> 2
            clk, tms, tdi = pins >> 2 & 1, pins & 1, pins >> 1 & 1
            if clk and not tap.tck:
                sampled.append((tms, tdi))
            tap.step(clk, tms, tdi)
            dut.g8.value = tap.tdo

    task = cocotb.start_soon(cable())
    await pex.run(0)
    tms = [1]*5 + [0, 1, 0, 0] + [0]*31 + [1, 1, 0] + [0]*5
    pairs = [(v, i % 2) for i, v in enumerate(tms)]
    words = [sum((m | d << 1) << (2*j) for j, (m, d) in enumerate(pairs[i:i+8]))
             for i in range(0, 48, 8)]
    rx = []
    for i in (0, 3):
        await pex.push(0, words[i:i+3])
        rx.extend(await _pop_n(pex, 0, 3))
    await ClockCycles(dut.clk, 20)
    task.cancel()
    assert sampled == pairs
    assert (sum((w >> 8) << (8*i) for i, w in enumerate(rx)) >> 9) & 0xFFFFFFFF == ident
