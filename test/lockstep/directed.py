"""L3 directed lockstep: short programs aimed at behaviour the random programs rarely reach.

Same bench as lockstep.py (RTL through the SPI bridge against the golden model, pads compared
every cycle and architectural state at every retirement), and in addition every host
register read and RX FIFO pop is compared with the model's value. Each scenario also checks
its result against the spec (isa.md) directly, so a model bug cannot hide an RTL bug.

The scenarios come from the first mutation run (test/mutation/results_1.md): each one
exercises a feature that survived a mutant there.

  crc       presets 0, 1, 2, 4 on "123456789" against the published check values (isa.md 11)
  timer     STATUS.timer running/expired after an expiry (isa.md 5.8, 7)
  irq       irq clear from an instruction (isa.md 5.13)
  push      PUSH iffull exactly at the threshold, and below it (isa.md 5.7)
  set_trap  SET with destination 5, 6 and 7 traps (isa.md 5.9, 9)
  step      DBG.step over instructions with delays (isa.md 9)
  nocrc     MOV from CRC and every CRC op trap on an engine built without a CRC unit (isa.md 5.8,
            5.12; skipped when every engine has one)

RTL-only (it reads internal signals), so it never runs at gate level."""
import os
import pathlib
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "sw"))
sys.path.insert(0, str(HERE.parents[1] / "sw" / "regs"))
import pex_regs as R  # noqa: E402
import pexsim  # noqa: E402
from pexasm.asm import assemble  # noqa: E402
from pexhost import Pex  # noqa: E402

import progs  # noqa: E402
from lockstep import N_ENG, Mirror  # noqa: E402

CHECK = {0: 0x19, 1: 0xB4C8, 2: 0x29B1, 4: 0xF4}      # isa.md 11, "123456789"
REFLECTED = {0, 1}                                     # presets with refin: bytes go LSB first


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.pex = Pex(dut, half_ns=80)
        self.e = 0 if progs.HAS_CRC[0] else 1          # engine with a CRC unit

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
        dut.ena.value = 1
        for s in ("ui_hi", "g9", "g10", "g8", "uio_drv", "sck", "mosi"):
            getattr(dut, s).value = 0
        dut.sda_dev.value = 1
        dut.scl_dev.value = 1
        dut.cs_n.value = 1
        dut.rst_n.value = 0
        self.m = pexsim.Chip(n_engines=N_ENG, imem_depth=64, fifo_depth=4,
                             has_codec=progs.HAS_CODEC[:N_ENG], has_crc=progs.HAS_CRC[:N_ENG])
        self.mirror = Mirror(dut, self.m, dut._log)
        await ClockCycles(dut.clk, 5)
        cocotb.start_soon(self.mirror.run())
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 4)

    def ok(self):
        assert self.mirror.mismatch is None, self.mirror.mismatch

    async def read(self, addr):
        """Host read, compared with the model's value at the same cycle."""
        n = len(self.mirror.reads)
        v = await self.pex.read(addr)
        self.ok()
        a, exp = self.mirror.reads[n]
        assert a == addr and v == exp, f"read {addr:#x}: rtl {v:#06x} model {exp:#06x}"
        return v

    async def pop(self, e):
        n = len(self.mirror.reads)
        level, words = await self.pex.pop(e, 1)
        self.ok()
        exp = self.mirror.reads[n][1]
        assert words[0] == exp, f"RX pop engine {e}: rtl {words[0]:#06x} model {exp:#06x}"
        return words[0]

    async def program(self, e, src, cfg=None, run=True):
        """Halt e, load src (assembly text or a word list), configure, PC 0, restart, run."""
        words = assemble(src).words if isinstance(src, str) else list(src)
        prog = assemble(src) if isinstance(src, str) else None
        await self.pex.ewrite(e, "DBG", 1)
        await self.pex.load(e, words + [0x0000] * (64 - len(words)))
        conf = {"CLKDIV_INT": 1, "CLKDIV_FRAC": 0, "WRAP": 63, "EXECCTRL": 0, "SHIFTCTRL": 0,
                "PINCTRL0": 0, "PINCTRL1": 0, "TMR_PRESCALE": 0}
        conf.update(prog.config if prog else {})
        conf.update(cfg or {})
        await self.pex.configure(e, conf)
        await self.pex.ewrite(e, "PC", 0)
        ctrl = await self.read(R.CTRL)
        await self.pex.write(R.CTRL, (ctrl & 0xF) | (1 << e) | (1 << (4 + e)))   # en + restart
        await self.pex.write(R.STATUS, 0xFFFF)                                   # clear bkpt/trap
        if run:
            await self.pex.run(e)
        self.ok()

    async def settle(self, cycles=200):
        await ClockCycles(self.dut.clk, cycles)
        self.ok()


async def crc(b):
    e = b.e
    for preset, check in CHECK.items():
        lines = [f"crc preset {preset}", "crc init"]
        for ch in b"123456789":
            v = int(f"{ch:08b}"[::-1], 2) if preset in REFLECTED else ch   # X[7] goes first
            lines += [f"ldx {v}", "crc feed 8"]
        lines += ["mov isr, crc", "push", "halt"]
        await b.program(e, "\n".join(lines))
        await b.settle(400)
        got = await b.pop(e)
        assert got == check, f"CRC preset {preset}: {got:#x}, published check value {check:#x}"


async def timer(b):
    # prescale 0: the timer counts cycles; nop [7] at one tick per cycle outlasts a count of 3
    await b.program(0, "tmr start 3\nnop [7]\nmov isr, status\npush\n"
                       "tmr start 40\nmov isr, status\npush\nhalt")
    await b.settle()
    st = await b.pop(0)
    assert (st >> 9) & 3 == 0b10, f"after expiry STATUS {st:#06x}: want running 0, expired 1"
    st = await b.pop(0)
    assert (st >> 9) & 3 == 0b01, f"while counting STATUS {st:#06x}: want running 1, expired 0"


async def irq(b):
    await b.pex.write(R.IRQ_FLAGS, 0xFF)                            # w1c: start clean
    await b.program(0, "irq set 2\nirq set 5\nirq clear 2\nirq set 6 rel\nirq clear 6 rel\nhalt")
    await b.settle()
    flags = await b.read(R.IRQ_FLAGS)
    assert flags == 1 << 5, f"IRQ_FLAGS {flags:#04x}: want only flag 5"
    await b.pex.write(R.IRQ_FLAGS, 0xFF)


async def push(b):
    # push_thresh 8, no autopush: 8 bits is at the threshold (push), 4 is below it (skip)
    await b.program(0, ".config push_thresh=8\nset x, 21\nin x, 8\npush iffull\n"
                       "in x, 4\npush iffull\nhalt")
    await b.settle()
    stat = await b.read(R.eng(0, R.E_FIFO_STAT))
    assert (stat >> 4) & 0xF == 1, f"FIFO_STAT {stat:#06x}: want one word pushed"
    assert (stat >> 9) & 0x1F == 4, f"FIFO_STAT {stat:#06x}: want isr_cnt 4 left"
    assert await b.pop(0) == 21


async def set_trap(b):
    for dst in (5, 6, 7):
        bad = 0x7000 | dst << 5 | 1
        words = assemble("set x, 9\nset y, 3").words + [bad] + assemble("set x, 1").words
        await b.program(0, words)
        await b.settle()
        st = await b.read(R.STATUS)
        assert (st >> 8) & 1 and st & 1, f"SET dst {dst}: STATUS {st:#06x}, want trap and halted"
        assert await b.read(R.eng(0, R.E_PC)) == 2
        assert await b.read(R.eng(0, R.E_X)) == 9
        await b.pex.write(R.STATUS, 0xFFFF)


async def step(b):
    # clkdiv 3 so a delay spans several cycles; every step must stop after the delay has run
    await b.program(0, "set x, 1 [5]\nset x, 2 [3]\nset x, 3\nset y, 7 [1]\njmp 0 [2]",
                    cfg={"CLKDIV_INT": 3}, run=False)
    for k in range(9):
        await b.pex.ewrite(0, "DBG", 0b11)                         # halt + step
        await b.settle(100)
        pc = await b.read(R.eng(0, R.E_PC))
        assert pc == (k + 1) % 5, f"step {k}: PC {pc}"
        await b.read(R.eng(0, R.E_X))
        assert (await b.read(R.STATUS)) & 1, "engine 0 should be halted between steps"
    await b.pex.run(0)                                              # free-run after stepping
    await b.settle(300)


async def nocrc(b):
    e = next((k for k in range(N_ENG) if not progs.HAS_CRC[k]), None)
    if e is None:
        b.dut._log.info("nocrc: every engine has a CRC unit, skipped")
        return
    for op in ("mov isr, crc", "crc init", "crc feed 8", "crc check", "crc preset 1"):
        await b.program(e, f"set x, 9\n{op}\nset x, 1")
        await b.settle()
        st = await b.read(R.STATUS)
        assert (st >> (8 + e)) & 1 and (st >> e) & 1, f"{op} on engine {e}: STATUS {st:#06x}"
        assert await b.read(R.eng(e, R.E_PC)) == 1, f"{op}: trap must leave PC on it"
        assert await b.read(R.eng(e, R.E_X)) == 9
        await b.pex.write(R.STATUS, 0xFFFF)


SCENARIOS = {"crc": crc, "timer": timer, "irq": irq, "push": push, "set_trap": set_trap,
             "step": step, "nocrc": nocrc}


@cocotb.test()
async def directed_lockstep(dut):
    b = Bench(dut)
    await b.start()
    for k in range(5):
        await b.pex.write(R.PIN_OWNER0 + k, 0)
    names = os.environ.get("SCENARIOS", " ".join(SCENARIOS)).split()
    for name in names:
        dut._log.info(f"scenario {name} at cycle {b.mirror.cycle}")
        await SCENARIOS[name](b)
        b.ok()
    dut._log.info(f"directed: {b.mirror.retired} retirements and {len(b.mirror.reads)} host "
                  f"reads compared over {b.mirror.cycle} cycles")
