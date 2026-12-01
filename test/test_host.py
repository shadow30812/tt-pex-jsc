# SPDX-License-Identifier: Apache-2.0
"""Host SPI bridge error reporting (docs/regs.yaml host_spi.status_byte).

The first byte on MISO of every frame is the status byte; its `err` bit (bit 2) says that
the previous frame had an error, and the next frame without one clears it. Error causes
(regs.yaml host_spi.commands): an RX FIFO pop while empty, a TX FIFO word while full, a
program load while the engine runs, an unknown command byte. The golden model has no SPI
bridge, so the lockstep benches cannot see this bit; this test checks it against the spec.

Also: CS_N held low while the chip comes out of reset is not a frame with an error.
Pins only, so it also runs at gate level."""
import cocotb
from cocotb.triggers import ClockCycles

from pexhost import Pex, R
from test import reset

ERR = 1 << 2


async def err_after(pex, what):
    """Run one frame (what), then return the err bit seen by the next frame."""
    await what()
    return bool(await pex.spi.status() & ERR)


@cocotb.test()
async def test_host_err(dut):
    await reset(dut)
    pex = Pex(dut)
    assert not await pex.spi.status() & ERR, "err set after reset"

    # a clean read: no error
    assert not await err_after(pex, lambda: pex.read(R.ID))
    # RX FIFO pop while empty: err, and the word reads 0x0000
    level, words = await pex.pop(0, 1)
    assert level == 0 and words == [0x0000]
    assert await pex.spi.status() & ERR, "pop from an empty RX FIFO did not set err"
    # ...and the next clean frame clears it (the status frame above was clean)
    assert not await pex.spi.status() & ERR, "err not cleared by a clean frame"

    # TX FIFO word while full (depth 4, engine 0 not running so nothing drains it)
    assert not await err_after(pex, lambda: pex.push(0, [1, 2, 3, 4]))
    assert await err_after(pex, lambda: pex.push(0, [5])), "push into a full TX FIFO: no err"

    # program load while the engine runs (it runs `jmp 0`, word 0x0000)
    await pex.load(0, [0x0000])
    await pex.write(R.CTRL, 0x1)
    await pex.ewrite(0, "DBG", 0)
    assert await err_after(pex, lambda: pex.load(0, [0xF000])), "load into a running engine: no err"
    await pex.ewrite(0, "DBG", 1)
    assert not await err_after(pex, lambda: pex.load(0, [0xF000])), "load into a halted engine: err"

    # unknown command byte (0x40 | 0x20 is not a command, regs.yaml "other")
    assert await err_after(pex, lambda: pex.spi.frame([0x60, 0, 0])), "unknown command: no err"
    assert not await pex.spi.status() & ERR


@cocotb.test()
async def test_host_err_cs_low_in_reset(dut):
    """CS_N low while rst_n rises, then released: no frame ran, so err must read 0."""
    await reset(dut)                     # starts the clock and sets the other inputs
    dut.cs_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1                  # CS_N still low: the bridge sees no falling edge
    await ClockCycles(dut.clk, 20)
    dut.cs_n.value = 1
    await ClockCycles(dut.clk, 20)
    pex = Pex(dut)
    assert not await pex.spi.status() & ERR, "err set by a CS_N pulse that spanned reset"
