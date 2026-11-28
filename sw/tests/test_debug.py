"""Run control and debug (isa.md 9, regs.yaml CTRL/STATUS/DBG, prog_load)."""

from helpers import (IN, IRQ, NOP, PULL, SET, SYS, TMR, W, go, retire_cycles, retires, run,
                     setup)
from pexsim import Chip
from pexsim import regs as R

HALT = SYS(1)
DBG = R.eng(0, "DBG")
STATUS = R.GLOBAL["STATUS"]


def test_reset_state():
    c = Chip()
    e = c.engines[0]
    assert e.halted and c.read_reg(DBG) & 1 == 1                       # DBG.halt resets to 1
    assert (e.pc, e.x, e.y, e.isr, e.isr_cnt, e.osr, e.osr_cnt, e.flag) == (0, 0, 0, 0, 0, 0, 16, 0)
    assert c.read_reg(R.GLOBAL["ID"]) == 0x5045 and c.read_reg(R.GLOBAL["VERSION"]) == 1
    assert c.read_reg(R.eng(0, "WRAP")) == 63 and c.read_reg(R.eng(0, "CLKDIV_INT")) == 1
    assert c.read_reg(R.eng(0, "CRC_CFG")) == 15 and c.read_reg(R.eng(0, "CRC_POLY_LO")) == 0x1021
    assert c.read_reg(STATUS) == 0xF                                   # all halted


def test_prog_load_only_while_halted():
    c = setup([NOP()])
    assert c.load(0, [HALT]) is False and c.engines[0].imem[0] == NOP()
    c.write_reg(DBG, 1)
    assert c.load(0, [HALT, HALT], start=10) is True and c.engines[0].imem[10:12] == [HALT] * 2


def test_host_halt_freezes_and_keeps_delay():
    # 9: halting freezes the engine at the end of the current cycle; a delay is kept
    c = setup([NOP(ds=5), NOP(), HALT])
    run(c, 2)                                      # NOP retires in 0; one delay tick in 1
    c.write_reg(DBG, 1)
    run(c, 10)
    assert len(retires(c)) == 1 and c.engines[0].delay == 4
    assert c.read_reg(STATUS) & 1
    c.write_reg(DBG, 0)                            # resume at cycle 12
    run(c, 6)
    assert retire_cycles(c)[1] == 16               # 4 remaining delay ticks: 12..15


def test_blocked_instruction_reattempted_from_scratch():
    # 9: "a blocked instruction is re-attempted from scratch (side-set again) on resume".
    # IRQ set-wait sets its flag on the first attempt only; after halt + resume it sets again.
    c = setup([IRQ(2, 0), HALT])
    run(c, 3)
    c.write_reg(DBG, 1)
    run(c, 1)
    c.write_reg(R.GLOBAL["IRQ_FLAGS"], 1)          # host clears the flag while halted
    run(c, 2)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0
    c.write_reg(DBG, 0)
    run(c, 5)
    assert not retires(c) and c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1


def test_single_step_runs_one_instruction_and_its_delay():
    c = setup([NOP(ds=2), NOP(), NOP()], start=False)
    c.write_reg(R.GLOBAL["CTRL"], 1)               # enabled, still halted
    run(c, 3)
    assert not retires(c)
    c.write_reg(DBG, R.dbg(halt=1, step=1))
    assert c.read_reg(DBG) & 2 == 0                # step is w1s, reads 0
    run(c, 10)
    assert retire_cycles(c) == [3] and c.engines[0].pc == 1 and c.engines[0].halted
    assert c.engines[0].delay == 0
    c.write_reg(DBG, R.dbg(halt=1, step=1))
    run(c, 5)
    assert retire_cycles(c) == [3, 13]


def test_step_waits_for_a_blocked_instruction():
    c = setup([PULL(), NOP()], start=False)
    c.write_reg(R.GLOBAL["CTRL"], 1)
    c.write_reg(DBG, R.dbg(halt=1, step=1))
    run(c, 5)
    assert not retires(c) and not c.engines[0].halted
    c.write_reg(R.eng(0, "TXFIFO"), 5)
    run(c, 3)
    assert len(retires(c)) == 1 and c.engines[0].halted and c.engines[0].osr == 5


def test_breakpoint_halts_before_and_resume_executes():
    c = setup([NOP(), SET(1, 1), SET(1, 2), NOP()], WRAP=R.wrap(top=3))
    c.write_reg(DBG, R.dbg(bp_en=1, bp_addr=2))
    run(c, 6)
    e = c.engines[0]
    assert e.halted and e.pc == 2 and e.x == 1 and [r["pc"] for r in retires(c)] == [0, 1]
    assert c.read_reg(STATUS) & (1 << 4)
    c.write_reg(STATUS, 1 << 4)                    # w1c
    assert not c.read_reg(STATUS) & (1 << 4)
    c.write_reg(DBG, R.dbg(bp_en=1, bp_addr=2))    # resume: executes pc 2 without stopping
    run(c, 8)
    assert [r["pc"] for r in retires(c)][2:] == [2, 3, 0, 1] and e.halted and e.pc == 2


def test_step_from_breakpoint_executes_it():
    c = setup([NOP(), SET(1, 3), NOP()])
    c.write_reg(DBG, R.dbg(bp_en=1, bp_addr=1))
    run(c, 4)
    assert c.engines[0].pc == 1 and c.engines[0].x == 0
    c.write_reg(DBG, R.dbg(halt=1, step=1, bp_en=1, bp_addr=1))
    run(c, 3)
    assert c.engines[0].pc == 2 and c.engines[0].x == 3 and c.engines[0].halted


def test_trap_status_and_retrap_on_resume():
    c = setup([NOP(), W(0xE, 0x12), NOP()])
    run(c, 4)
    assert c.engines[0].trapped and c.engines[0].pc == 1
    assert c.read_reg(STATUS) & 0x101 == 0x101
    c.write_reg(STATUS, 1 << 8)
    assert not c.engines[0].trapped
    c.write_reg(DBG, 0)
    run(c, 2)
    assert c.engines[0].trapped and len(retires(c)) == 1


def test_trap_does_not_side_set():
    c = setup([W(0xE, 0, ds=0b1000)], EXECCTRL=R.execctrl(ss_count=1),
              PINCTRL1=R.pinctrl1(ss_base=13))
    run(c, 2)
    assert c.engines[0].trapped and c.engines[0].pin_out == 0


def test_restart_resets_listed_state_only():
    # 9 restart: ISR, isr_cnt, osr_cnt, delay, timer, divider, barrier cleared; PC, X, Y,
    # OSR contents, FLAG, FIFOs kept
    c = setup([SET(1, 5), SET(2, 6), SET(4, 1), IN(1, 4), TMR(2, 40), NOP(ds=9), NOP()])
    c.write_reg(R.eng(0, "TXFIFO"), 0x42)
    run(c, 7)
    e = c.engines[0]
    assert e.delay > 0 and e.t_running
    e.osr = 0x7777
    c.write_reg(R.GLOBAL["CTRL"], 1 | 1 << 4)
    assert (e.isr, e.isr_cnt, e.osr_cnt, e.delay, e.t_running, e.t_expired) == (0, 0, 16, 0, 0, 0)
    assert (e.pc, e.x, e.y, e.osr, e.flag, e.txfifo) == (6, 5, 6, 0x7777, 1, [0x42])
    run(c, 1)
    assert retire_cycles(c)[-1] == 7               # delay cleared: next instruction at once


def test_disable_via_ctrl_en():
    c = setup([NOP()], WRAP=R.wrap(top=0))
    run(c, 3)
    c.write_reg(R.GLOBAL["CTRL"], 0)
    run(c, 5)
    assert len(retires(c)) == 3 and c.engines[0].halted
    assert c.read_reg(R.eng(0, "DBG")) & 1 == 0    # DBG.halt untouched


def test_rwh_registers_and_pc_write():
    c = setup([NOP(), NOP(), NOP(), SET(1, 1), HALT], start=False)
    c.write_reg(R.eng(0, "PC"), 3)
    for name, v in (("Y", 0xAAAA), ("ISR", 0x1234), ("OSR", 0x4321)):
        c.write_reg(R.eng(0, name), v)
    go(c, 0)
    run(c, 3)
    e = c.engines[0]
    assert [r["pc"] for r in retires(c)] == [3, 4]
    assert (e.y, e.isr, e.osr) == (0xAAAA, 0x1234, 0x4321)
    assert c.read_reg(R.eng(0, "PC")) == 5
