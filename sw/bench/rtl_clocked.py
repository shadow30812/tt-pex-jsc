"""Read PEX pins with external clocked receivers at 48 or 50 MHz."""
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, FallingEdge

from test import Pex, reset

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from helpers import firmware


async def prepare(dut, name, count, div, words):
    await reset(dut)
    pex = Pex(dut)
    program = firmware(name)
    assert len(program.words) <= 64
    await pex.load(0, program.words)
    await pex.configure(0, dict(program.config, CLKDIV_INT=div))
    await pex.enable(1)
    for pin in range(count):
        await pex.set_owner(pin, 2)
    if words:
        await pex.push(0, words)
    return pex


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def apa102(dut):
    pex = await prepare(dut, "apa102", 2, 5, [0xFF12, 0x3456, 0xE9AB, 0xCDEF])
    bits = []

    async def strip():
        while True:
            await RisingEdge(dut.scl)
            assert int(dut.uio_oe.value) == 3
            bits.append(str(int(dut.sda.value)))

    receiver = cocotb.start_soon(strip())
    await pex.run(0)
    await ClockCycles(dut.clk, 3000)
    receiver.cancel()
    assert len(bits) == 128
    packet = int("".join(bits), 2).to_bytes(16, "big")
    assert packet == bytes.fromhex("00000000 ff123456 e9abcdef ffffffff")
    assert not int(dut.scl.value)


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def microwire(dut):
    pex = await prepare(dut, "microwire", 3, 16, [0xD280])
    dut.g8.value = 1

    async def memory():
        command = 0
        for _ in range(9):
            await RisingEdge(dut.scl)
            assert int(dut.uio_out.value) & 4
            command = command * 2 + int(dut.sda.value)
        assert command >> 6 == 0b110 and command & 63 == 0x25
        dut.g8.value = 0
        for bit in range(15, -1, -1):
            await RisingEdge(dut.scl)
            assert int(dut.uio_out.value) & 4
            await ClockCycles(dut.clk, 3)
            dut.g8.value = (0xA35C >> bit) & 1
        await FallingEdge(dut.scl)

    target = cocotb.start_soon(memory())
    await pex.run(0)
    await target
    await ClockCycles(dut.clk, 80)
    assert int(dut.uio_out.value) & 6 == 0
    _, reply = await pex.pop(0, 1)
    assert reply == [0xA35C]
