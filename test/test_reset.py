# SPDX-License-Identifier: Apache-2.0
"""Reset-and-reload test

Each round: both engines send UART bytes (one on G13, one open drain on G2), the host owns G3
as a driven GPIO, and random host reads share the SPI bridge. At a random moment, and at a
random point inside the clock period, rst_n is pulled low for a random number of cycles,
often in the middle of a host SPI frame. Then:

  1. from the second clock edge after rst_n falls until the host writes PIN_OWNER, every
     uio pad is undriven (uio_oe = 0) and every protocol output G13-G18 is 0 (F-RST-1);
  2. after reset, before any reload: ID reads back, CTRL, IRQ_EN and all PIN_OWNER read 0,
     and the engines stay halted (no output while the host writes config registers);
  3. the host reloads everything (the boot sequence, docs/bringup.md), with the engines' jobs
     swapped from the round before, and both UART streams arrive intact.

SEED=<n> fixes the round timings and data; ROUNDS=<n> (default 4). Pins only, so the test
also runs at gate level, where a flop without reset starts at X and fails check 1 or 3."""
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer, with_timeout
from cocotbext.uart import UartSink

from pexhost import Pex, R
from chip_timing import CLK_NS
from test import BAUD, TX_PIN, UART_TX, reset, uart_cfg

OD_PIN = 2                       # G2 = uio[2], open drain, tb.v wire g2
GPIO_PIN = 3                     # G3 = uio[3], host GPIO, push-pull


def uart_on(pin):
    cfg = uart_cfg(BAUD)
    cfg["PINCTRL0"] = (1 << 10) | (pin << 5)
    cfg["PINCTRL1"] = pin << 8
    return cfg


class PadMonitor:
    """Checks every clock edge, while armed, that no pad is driven."""

    def __init__(self, dut):
        self.dut = dut
        self.armed = False
        self.cycles = 0
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.dut
        while True:
            await RisingEdge(d.clk)
            await FallingEdge(d.clk)          # pads are registered: look mid-cycle
            if not self.armed:
                continue
            oe = d.uio_oe.value
            uo = d.uo_out.value
            assert oe.is_resolvable and int(oe) == 0, f"uio_oe = {oe} after reset"
            assert uo[7:2].is_resolvable and int(uo[7:2]) == 0, f"uo_out = {uo} after reset"
            self.cycles += 1


async def boot(dut, pex, swap, msgs):
    """Boot sequence: load, configure, enable, run, hand out pins. Returns the stream tasks."""
    jobs = [(TX_PIN, dut.g13), (OD_PIN, dut.g2)]
    if swap:
        jobs.reverse()
    for e, (pin, _) in enumerate(jobs):
        await pex.load(e, UART_TX)
        await pex.configure(e, uart_on(pin))
    await pex.write(R.PIN_OD, 1 << OD_PIN)
    await pex.enable(0b0011)
    await pex.run(0)
    await pex.run(1)
    # the pad monitor stops here: from now on the host is allowed to drive pins
    return jobs


async def stream(dut, pex, e, line, msg):
    sink = UartSink(line, baud=BAUD, bits=8)
    await pex.send(e, list(msg))
    got = bytearray()
    for _ in msg:
        got += await with_timeout(sink.read(1), 200, "us")
    return bytes(got)


async def noise(dut, pex, rng):
    while True:
        await ClockCycles(dut.clk, rng.randrange(0, 200))
        await pex.read(rng.choice([R.ID, R.TSTAMP, R.STATUS, R.CTRL]))


@cocotb.test()
async def reset_reload(dut):
    seed = int(os.environ.get("SEED") or random.randrange(2**32))
    rounds = int(os.environ.get("ROUNDS") or 4)
    dut._log.info(f"SEED={seed} ROUNDS={rounds}")
    rng = random.Random(seed)
    await reset(dut)
    pex = Pex(dut)
    mon = PadMonitor(dut)

    for rnd in range(rounds + 1):
        swap = rnd % 2 == 1
        # ---- after reset (or at power-up): nothing driven, registers at reset values
        mon.armed = True
        assert await pex.read(R.ID) == 0x5045, "ID after reset"
        for reg in (R.CTRL, R.IRQ_EN, R.PIN_OWNER0, R.PIN_OWNER1, R.PIN_OWNER2,
                    R.PIN_OWNER3, R.PIN_OWNER4):
            v = await pex.read(reg)
            assert v == 0, f"register {reg:#x} = {v:#x} after reset"
        jobs = await boot(dut, pex, swap, None)
        await ClockCycles(dut.clk, rng.randrange(0, 400))   # engines running, pins unowned
        mon.armed = False

        # ---- hand out pins, start traffic
        for e, (pin, _) in enumerate(jobs):
            await pex.set_owner(pin, 2 + e)
        await pex.write(R.GPIO_OUT_LO, 1 << GPIO_PIN)
        await pex.write(R.GPIO_OE_LO, 1 << GPIO_PIN)
        await pex.set_owner(GPIO_PIN, 1)
        await ClockCycles(dut.clk, 3)
        assert int(dut.uio_oe.value) >> GPIO_PIN & 1, "host GPIO not driven before reset"

        msgs = [bytes(rng.randrange(256) for _ in range(rng.randrange(4, 12))) for _ in jobs]
        tasks = [cocotb.start_soon(stream(dut, pex, e, line, msgs[e]))
                 for e, (_, line) in enumerate(jobs)]
        if rnd == rounds:                    # last round: no reset, the streams must finish
            for e, t in enumerate(tasks):
                got = await t
                assert got == msgs[e], f"engine {e}: sent {msgs[e]!r}, got {got!r}"
            dut._log.info(f"final round: both streams intact; {mon.cycles} cycles checked "
                          "with no pad driven")
            break
        hum = cocotb.start_soon(noise(dut, pex, rng))

        # ---- reset at a random moment, at a random point in the clock period
        await ClockCycles(dut.clk, rng.randrange(200, 4000))
        await Timer(rng.randrange(1, int(CLK_NS)), "ns")
        dut.rst_n.value = 0
        hold = rng.randrange(1, 30)
        for t in tasks + [hum]:
            t.cancel()
        dut.cs_n.value = 1                   # the host notices and abandons its frame
        dut.sck.value = 0
        await ClockCycles(dut.clk, 2)
        mon.armed = True
        await ClockCycles(dut.clk, hold)
        dut.rst_n.value = 1
        quiet = rng.randrange(0, 300)
        await ClockCycles(dut.clk, 2 + quiet)
        dut._log.info(f"round {rnd}: reset held {hold} cycles, then {quiet} quiet cycles; "
                      f"engines {'swapped' if swap else 'straight'}")
