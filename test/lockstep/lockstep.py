"""L3 random lockstep: RTL (through the real SPI bridge) against the golden model pexsim.

The model runs in lockstep from reset. Every host access is made on the RTL through the
SPI bridge; the bench watches the bridge's internal strobes (register write/read, program
load, FIFO push/pop) and replays each one into the model on the cycle it takes effect.
Every cycle the pads (uo_out[7:1], uio_out, uio_oe) are compared; every retired
instruction's architectural state is compared the cycle after it retires.

RTL-only (it reads internal signals), so it never runs at gate level."""
import os
import pathlib
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))                         # spi_host, pexhost
sys.path.insert(0, str(HERE.parents[1] / "sw"))              # pexsim
sys.path.insert(0, str(HERE.parents[1] / "sw" / "regs"))     # pex_regs
import pex_regs as R  # noqa: E402
import pexsim  # noqa: E402
from pexhost import Pex  # noqa: E402

import progs  # noqa: E402

N_ENG = 2
CYCLES = int(os.environ.get("CYCLES", "6000"))
STATE = ["pc", "x", "y", "isr", "osr", "isr_cnt", "osr_cnt", "flag"]
CODEC = progs.CODEC
# codec state compared every cycle when the codec is built (pex_codec.v / pexsim/codec.py)
CDC_STATE = ["txb", "txn", "busy", "tacc", "lvl", "trun", "tlast", "stuff", "eop_req", "eop", "md",
             "underrun", "sym", "tv", "tse0", "rstate", "seen", "racc", "pl", "rrun", "rlast",
             "hist", "rxb", "rxn", "stuff_err", "overrun", "lq"]


def i(sig):
    return int(sig.value)


class Mirror:
    """Replays the RTL's host-side strobes into the model and compares every cycle."""

    def __init__(self, dut, model, log):
        self.dut, self.m, self.log = dut, model, log
        self.top = dut.user_project
        self.cycle = 0
        self.pending = []          # (engine, rtl cycle) retirements to check next cycle
        self.retired = 0
        self.mismatch = None
        self.ops = [0] * 16          # retirements per opcode (coverage)
        self.last_ret = [0] * N_ENG  # cycle of each engine's last retirement
        self.recoveries = 0
        self.reads = []              # model values of host reads, in order (directed test)
        self.cdc_cov = dict(tx_busy=0, rx_active=0, rx_ended=0, rx_bits=0, stuff_err=0, overrun=0,
                            underrun=0, eop=0)

    def engine(self, e):
        return getattr(self.top, "g_eng")[e].u_eng

    async def run(self):
        top, m = self.top, self.m
        # model cycle 0 = the first cycle in which the synchronized reset is low
        while True:
            await RisingEdge(self.dut.clk)
            await ReadOnly()
            if not i(top.rst):
                break
        while True:
            if self.cycle:
                await RisingEdge(self.dut.clk)
                await ReadOnly()
            if i(top.tstamp) != self.cycle & 0xFFFF:
                self.fail(f"cycle {self.cycle}: TSTAMP {i(top.tstamp)}, bench out of step")
                return
            # 1. retirements of the previous cycle: RTL registers now hold their results
            for e, cyc in self.pending:
                rec = next((r for r in m.retired if r["engine"] == e and r["cycle"] == cyc), None)
                eng = self.engine(e)
                got = {k: i(getattr(eng, k)) for k in STATE}
                if rec is None:
                    self.fail(f"RTL engine {e} retired pc={got['pc']} at cycle {cyc}; model did not")
                    return
                exp = {k: rec[k] for k in STATE}
                exp["pc"] = rec["next_pc"]          # rec["pc"] is the retired instruction's address
                if got != exp:
                    self.fail(f"engine {e} cycle {cyc} pc {rec['pc']} insn {rec['insn']:#06x}: rtl {got} model {exp}")
                    return
                self.retired += 1
                self.ops[rec["insn"] >> 12] += 1
                if os.environ.get("LSDEBUG") and self.retired < 60:
                    self.log.info(f"ret e{e} c{cyc} pc{rec['pc']} {rec['insn']:04x}")
            m.retired = [r for r in m.retired if r["cycle"] >= self.cycle]
            # 1b. codec state at the start of this cycle
            if CODEC:
                for e in [k for k in range(N_ENG) if progs.HAS_CODEC[k]]:
                    cdc = self.engine(e).g_codec.u_codec
                    raw = {k: getattr(cdc, k).value for k in CDC_STATE}
                    if not all(v.is_resolvable for v in raw.values()):
                        self.fail(f"cycle {self.cycle} engine {e} codec X/Z: "
                                  + str({k: str(v) for k, v in raw.items() if not v.is_resolvable}))
                        return
                    got = {k: int(v) for k, v in raw.items()}
                    exp = {k: int(getattr(m.engines[e].codec, k)) for k in CDC_STATE}
                    if got != exp:
                        diff = {k: (got[k], exp[k]) for k in CDC_STATE if got[k] != exp[k]}
                        self.fail(f"cycle {self.cycle} engine {e} codec (rtl, model): {diff}")
                        return
                    c = self.cdc_cov
                    c["tx_busy"] += got["busy"]
                    c["rx_active"] += got["rstate"] == 2
                    c["rx_ended"] += got["rstate"] == 3
                    c["rx_bits"] += got["rxn"] > 0
                    c["stuff_err"] += got["stuff_err"]
                    c["overrun"] += got["overrun"]
                    c["underrun"] += got["underrun"]
                    c["eop"] += got["eop"] != 0
            if os.environ.get("LSDEBUG") and self.cycle % 2000 == 0:
                for e in range(N_ENG):
                    me = m.engines[e]
                    self.log.info(f"dbg c{self.cycle} e{e} pc={me.pc} halt={me.dbg_halt} run={me.running} "
                                  f"tx={len(me.tx.q) if hasattr(me.tx, 'q') else me.tx} osr_cnt={me.osr_cnt} "
                                  f"cdc={f'{me.codec.stat():#x}' if me.codec else None}")
            # 2. step the model through this cycle and compare pads
            out = m.step(i(self.dut.ui_in), i(self.dut.uio_in))
            exp = (out["uo_out"] >> 1, out["uio_out"], out["uio_oe"])
            got = (i(self.dut.uo_out) >> 1, i(self.dut.uio_out), i(self.dut.uio_oe))
            if exp != got:
                self.fail(f"cycle {self.cycle} pads (uo[7:1], uio_out, uio_oe): rtl "
                          f"{[hex(v) for v in got]} model {[hex(v) for v in exp]}")
                return
            # 3. model retirements this cycle must match RTL retire strobes
            rtl_ret = [e for e in range(N_ENG) if i(self.engine(e).retire)]
            mod_ret = sorted({r["engine"] for r in m.retired if r["cycle"] == self.cycle})
            if rtl_ret != mod_ret:
                for e in range(N_ENG):
                    me, re_ = m.engines[e], self.engine(e)
                    self.log.error(
                        f"  engine {e}: model pc={me.pc} delay={me.delay} attempted={me.attempted} "
                        f"tmr cnt={me.t_count} run={me.t_running} exp={me.t_expired} | rtl pc={i(re_.pc)} "
                        f"delay={i(re_.delay)} stalled={i(re_.stalled)} tick={i(re_.tick)} "
                        f"tmr cnt={i(re_.tmr_cnt)} run={i(re_.tmr_run)} exp={i(re_.tmr_exp)}")
                    self.log.error(
                        f"    model halt={me.dbg_halt} div cnt={me.div_cnt} acc={me.div_acc} | rtl halt={i(re_.halt)} "
                        f"div cnt={i(re_.u_div.cnt)} acc={i(re_.u_div.acc)}")
                self.fail(f"cycle {self.cycle}: rtl retired engines {rtl_ret}, model {mod_ret}")
                return
            self.pending = [(e, self.cycle) for e in rtl_ret]
            for e in rtl_ret:
                self.last_ret[e] = self.cycle
            # 4. host strobes that take effect at the end of this cycle
            spi = top.u_spi
            if i(spi.reg_we):
                if os.environ.get("LSDEBUG"):
                    self.log.info(f"wr c{self.cycle} {i(spi.reg_addr):#x} = {i(spi.reg_wdata):#x}")
                m.write_reg(i(spi.reg_addr), i(spi.reg_wdata))
            if i(spi.reg_re):
                self.reads.append((i(spi.reg_addr), m.read_reg(i(spi.reg_addr))))   # + side effects
            sel = i(spi.sel_eng)
            if i(spi.prog_we):
                m.load(sel, [i(spi.prog_data)], start=i(spi.prog_addr))
            if i(spi.ftx_we):
                m.write_reg(R.eng(sel, R.E_TXFIFO), i(spi.ftx_data))
            if i(spi.frx_re):
                self.reads.append((R.eng(sel, R.E_RXFIFO), m.read_reg(R.eng(sel, R.E_RXFIFO))))
            self.cycle += 1

    def fail(self, msg):
        self.mismatch = msg
        self.log.error(msg)


async def pins(dut, rng):
    """Random but slowly changing pad inputs (protocol inputs only, not the SPI pins)."""
    while True:
        await RisingEdge(dut.clk)
        if rng.random() < 0.05:
            v = rng.randrange(32)
            dut.g8.value, dut.ui_hi.value = v & 1, v >> 1
        if rng.random() < 0.05:
            dut.uio_drv.value = rng.randrange(256)


@cocotb.test()
async def random_lockstep(dut):
    seed = int(os.environ.get("SEED") or random.randrange(2**32))
    rng = random.Random(seed)
    dut._log.info(f"SEED={seed}")
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_hi.value = 0
    dut.g9.value = 0
    dut.g10.value = 0
    dut.g8.value = 0
    dut.uio_drv.value = 0
    dut.sda_dev.value = 1
    dut.scl_dev.value = 1
    dut.sck.value = 0
    dut.cs_n.value = 1
    dut.mosi.value = 0
    dut.rst_n.value = 0
    model = pexsim.Chip(n_engines=N_ENG, imem_depth=64, fifo_depth=4,
                        has_codec=progs.HAS_CODEC[:N_ENG], has_crc=progs.HAS_CRC[:N_ENG])
    mirror = Mirror(dut, model, dut._log)
    await ClockCycles(dut.clk, 5)
    cocotb.start_soon(mirror.run())           # waits for the synchronized reset to fall
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)
    cocotb.start_soon(pins(dut, rng))

    pex = Pex(dut, half_ns=80)
    images = []
    link = None
    if all(progs.HAS_CODEC[:2]) and rng.random() < 0.7:   # engine 0 -> engine 1 codec link
        pair, pair_cfg, link_pin, link_n = progs.codec_pair(rng)
        link = (link_pin, link_n)
        dut._log.info(f"codec link on pin {link_pin} ({link_n} pins)")
    for e in range(N_ENG):
        img = pair[e] if link else progs.program(rng, e=e)
        images.append(img)
        img = img + [0x0000] * (64 - len(img))   # IMEM is undefined until written (isa.md 2)
        cfg = pair_cfg[e] if link else progs.engine_cfg(rng, len(img), e)
        dut._log.info(f"engine {e} cfg: " + " ".join(f"{k}={v:#x}" for k, v in cfg.items()))
        await pex.load(e, img)
        await pex.configure(e, cfg)
    # every pin owned by someone, so every engine output is visible at the pads
    for k in range(5):
        v = 0
        for j in range(5):
            v |= rng.choice([1, 2, 3, 2, 3]) << (3 * j)
        if link:                                      # link pins belong to engine 0
            for j in range(5):
                if link[0] <= 5 * k + j < link[0] + link[1]:
                    v = (v & ~(7 << (3 * j))) | (2 << (3 * j))
        await pex.write(R.PIN_OWNER0 + k, v & (0x7FFF if k < 4 else 0x0FFF))
    await pex.write(R.PIN_OD, rng.randrange(256))
    await pex.write(R.IRQ_EN, rng.randrange(256))
    await pex.write(R.CTRL, (1 << N_ENG) - 1)
    for e in range(N_ENG):
        await pex.run(e)
    dut._log.info("programs: " + " | ".join(" ".join(f"{w:04x}" for w in img) for img in images))

    async def recover(e):
        """An engine that stopped retiring (blocked for good, halted, trapped): halt it,
        sometimes load a new program and config (reset-reload), PC = 0, restart, run."""
        await pex.ewrite(e, "DBG", 1)
        if rng.random() < 0.5:
            img = progs.program(rng, e=e)
            cfg = progs.engine_cfg(rng, len(img), e)
            await pex.load(e, img + [0x0000] * (64 - len(img)))
            await pex.configure(e, cfg)
            dut._log.info(f"engine {e} reload: " + " ".join(f"{w:04x}" for w in img))
        await pex.ewrite(e, "PC", 0)
        if rng.random() < 0.3:
            await pex.ewrite(e, "X", rng.randrange(1 << 16))
        await pex.write(R.CTRL, ((1 << N_ENG) - 1) | (1 << (4 + e)))     # restart[e] (w1s)
        await pex.write(R.STATUS, 0xFFFF)                               # clear bkpt/trap (w1c)
        await pex.run(e)
        mirror.recoveries += 1
        dut._log.info(f"engine {e} recovered at cycle {mirror.cycle}")
        mirror.last_ret[e] = mirror.cycle

    # host traffic: keep TX FIFOs fed, drain RX FIFOs, occasionally poke registers
    start = mirror.cycle
    if link:                    # count stalls from here, not from reset (config takes ~28k cycles)
        mirror.last_ret = [mirror.cycle] * N_ENG
    while mirror.cycle - start < CYCLES and mirror.mismatch is None:
        for k in range(N_ENG):
            if mirror.cycle - mirror.last_ret[k] > (12000 if link else 1500):
                await recover(k)
        e = rng.randrange(N_ENG)
        r = rng.random()
        if link:                                      # feed the transmitter, drain the receiver
            e = 0 if r < 0.45 else 1
        if r < 0.45:
            await pex.push(e, [rng.randrange(1 << 16) for _ in range(rng.randrange(1, 3))])
        elif r < 0.8:
            await pex.pop(e, rng.randrange(1, 3))
        elif r < 0.9:
            await pex.write(R.IRQ_FLAGS, rng.randrange(256))
        else:
            await pex.read(R.eng(e, R.E_FIFO_STAT))
    assert mirror.mismatch is None, f"SEED={seed}: {mirror.mismatch}"
    dut._log.info(f"SEED={seed}: {mirror.retired} retirements compared over {mirror.cycle} cycles, "
                  f"{mirror.recoveries} halt/reload/restart recoveries")
    names = "JMP JMPF WAIT IN OUT PUSHPULL MOV SET LDX LDY ALU CRC IRQ TMR CODEC SYS".split()
    dut._log.info("COVERAGE " + " ".join(f"{n}={c}" for n, c in zip(names, mirror.ops)))
    if CODEC:
        dut._log.info("CODEC COVERAGE (engine-cycles) "
                      + " ".join(f"{k}={v}" for k, v in mirror.cdc_cov.items()))
