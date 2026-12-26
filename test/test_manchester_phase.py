"""Compare 10 Mbit/s Manchester at 40, 48 and 50 MHz across 16 RX phases."""
import os

import cocotb
from cocotb.triggers import ClockCycles, Timer

from chip_timing import CLK_PS
from test import _codec_bench, _capture_pin, _pop_n, R


@cocotb.test()
@cocotb.parametrize(phase=list(range(16)))
async def test_manchester_phase(dut, phase):
    div = {20000: 80, 20832: 77, 25000: 64}[CLK_PS]
    rx_div = int(os.getenv("PEX_MANCHESTER_RX_DIV", str(div)))
    pex, codec, _ = await _codec_bench(dut)
    assert codec[1]
    import test_codec as U
    tx_pin, rx_pin = 0, 3
    data = [0x5A0F, 0x8001, 0xFFFF, 0x0001]              # bit 0 is 1: the first edge is mid-bit
    man = {"SHIFTCTRL": U.SHIFT16, "CDC_BITP": div}

    await pex.load(1, U.TX1)
    await pex.configure(1, {**man, "CDC_CTRL": U.ctrl(2, idle_drive=1), "CDC_PINS": tx_pin})
    await pex.set_owner(tx_pin, 3)
    await pex.enable(0b0010)
    await pex.push(1, data)
    wave = []
    task = _capture_pin(dut, tx_pin, wave, idle=0)
    await pex.run(1)
    for _ in range(200):
        if (await pex.read(R.IRQ_FLAGS)) & 2 or (await pex.eread(1, "DBG")) & 1:
            break
    await ClockCycles(dut.clk, 20)
    task.cancel()
    bits = [(w >> i) & 1 for w in data for i in range(16)]
    # The first edge is mid-bit. Round the half-bit and bit boundaries
    # up to the next output clock, using the divider's sixteenth-cycle units.
    ref = []
    for k, bit in enumerate(bits):
        for t in range((k * div + 15) // 16, ((k + 1) * div + 15) // 16):
            ref.append(1 - bit if t * 16 < k * div + div // 2 else bit)
    t0 = wave.index(1) - (div // 2 + 15) // 16
    assert wave[t0:t0 + len(ref)] == ref
    dut._log.info("TX 64 bits matched configured cycle divider")

    async def drive(offset):
        # Use an independent 100 ns bit, without rounding to a chip clock.
        await Timer(1000000 + offset, unit="ps")
        for bit in bits:
            for level in [1 - bit, bit]:
                dut.uio_drv.value = 0xF7 | (level << rx_pin)
                await Timer(50, unit="ns")
        dut.uio_drv.value = 0xF7

    dut.uio_drv.value = 0xF7
    await pex.ewrite(1, "DBG", 1)
    await pex.load(1, U.RX1)
    await pex.configure(1, {**man, "CDC_BITP": rx_div, "CDC_CTRL": U.ctrl(2),
                            "CDC_PINS": rx_pin << 5, "PC": 0})
    await pex.run(1)
    await ClockCycles(dut.clk, 20)
    task = cocotb.start_soon(drive(phase * CLK_PS // 16))
    got = await _pop_n(pex, 1, 4, tries=70)
    await task
    assert got == data
