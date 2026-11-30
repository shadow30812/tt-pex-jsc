"""FIFOs (isa.md 2, regs.yaml TXFIFO/RXFIFO/FIFO_STAT), autopush/autopull streaming,
IRQ (5.13) and the SYNC barrier with unequal dividers (8)."""

from helpers import (IN, IRQ, JMP, MOV, NOP, OUT, PULL, PUSH, SET, SYS, WAIT, go, retire_cycles,
                     retires, run, setup)
from pexsim import Chip
from pexsim import regs as R

HALT = SYS(1)


def test_tx_fifo_depth_and_drop():
    c = Chip()
    for v in range(6):
        c.write_reg(R.eng(0, "TXFIFO"), v)
    assert c.engines[0].txfifo == [0, 1, 2, 3]               # FIFO_DEPTH 4, rest dropped
    assert c.read_reg(R.eng(0, "FIFO_STAT")) & 0xF == 4
    assert c.read_reg(R.eng(0, "TXFIFO")) == 0               # wo


def test_rx_read_pops_and_empty_reads_0():
    c = setup([SET(1, 7), IN(1, 16), PUSH(), SET(1, 9), IN(1, 16), PUSH(), HALT])
    run(c, 8)
    st = c.read_reg(R.eng(0, "FIFO_STAT"))
    assert (st >> 4) & 0xF == 2
    assert [c.read_reg(R.eng(0, "RXFIFO")) for _ in range(3)] == [7, 9, 0]


def test_fifo_stat_flag_and_isr_cnt():
    c = setup([SET(4, 1), IN(3, 5), HALT])
    run(c, 3)
    st = c.read_reg(R.eng(0, "FIFO_STAT"))
    assert (st >> 8) & 1 == 1 and (st >> 9) & 31 == 5


def test_host_push_same_edge_as_engine_pop_is_accepted():
    c = setup([PULL(), HALT], start=False)
    for v in range(4):
        c.write_reg(R.eng(0, "TXFIFO"), v)
    go(c, 0)
    run(c, 1)                                               # engine pops in cycle 0
    c.write_reg(R.eng(0, "TXFIFO"), 99)
    assert c.engines[0].txfifo == [1, 2, 3, 99]


def test_autopull_autopush_stream():
    # out x, 8 (autopull at 16) / in x, 8 (autopush 8): 2 bytes per TX word, 1 per RX word
    c = setup([OUT(1, 8), IN(1, 8)], WRAP=R.wrap(top=1),
              SHIFTCTRL=R.shiftctrl(pull_thresh=0, push_thresh=8, autopull=1, autopush=1))
    c.write_reg(R.eng(0, "TXFIFO"), 0xA1B2)
    c.write_reg(R.eng(0, "TXFIFO"), 0xC3D4)
    got = []
    for _ in range(40):
        c.step()
        while c.read_reg(R.eng(0, "FIFO_STAT")) >> 4 & 0xF:
            got.append(c.read_reg(R.eng(0, "RXFIFO")))
    assert got == [0xA1, 0xB2, 0xC3, 0xD4]


def test_chain_pipeline_two_engines():
    # 5.7 push chain: engine 0 -> engine 1 TX FIFO; engine 1 pulls and pushes to its RX FIFO
    c = setup([IN(1, 16), PUSH(chain=1), JMP(0, 0)], start=False)
    c.write_reg(R.eng(0, "X"), 0x1111)
    setup([PULL(), MOV(5, 1, 7), PUSH(), JMP(0, 0)], e=1, chip=c, start=False)
    go(c, 0, 1)
    run(c, 40)
    rx = c.engines[1].rxfifo
    assert len(rx) == 4 and set(rx) == {0xEEEE}             # inverted copies, RX full


# ---------------------------------------------------------------- SYNC barrier (8)
def two(prog0, prog1, div0=1, div1=1):
    c = setup(prog0, start=False, CLKDIV_INT=div0)
    setup(prog1, e=1, chip=c, start=False, CLKDIV_INT=div1)
    go(c, 0, 1)
    return c


def test_sync_equal_dividers_same_cycle():
    c = two([SYS(4, 3), HALT], [NOP(), SYS(4, 3), HALT], 2, 2)
    run(c, 10)
    # e1 attempts sync in cycle 2 -> arrival visible in 3 -> release in 3 -> both tick in 4
    assert retire_cycles(c, 0)[0] == 4 and retire_cycles(c, 1)[1] == 4


def test_sync_unequal_dividers():
    # 8 / D12: per-engine release, each retires on its first tick at or after the release
    c = two([SYS(4, 3), HALT], [NOP(ds=1), SYS(4, 3), HALT], 1, 3)
    run(c, 12)
    assert retire_cycles(c, 0)[0] == 7                     # e1 arrives in cycle 6
    assert retire_cycles(c, 1)[1] == 9                     # e1's next tick
    assert not c.engines[0].arrival and not c.engines[1].arrival


def test_sync_slow_engine_arrives_first():
    c = two([NOP(ds=9), SYS(4, 3), HALT], [SYS(4, 3), HALT], 1, 4)
    run(c, 20)
    # e0 attempts sync in cycle 10; release in 11; e1 ticks at 0,4,8,12 -> retires 12
    assert retire_cycles(c, 0)[1] == 11 and retire_cycles(c, 1)[0] == 12


def test_sync_mask_names_disabled_engine_never_releases():
    c = setup([SYS(4, 3), HALT])
    run(c, 30)
    assert not retires(c) and c.engines[0].arrival


def test_sync_named_by_another_mask_waits_for_its_own():
    # 8 (D12, decided after lockstep seed 700996577): e0 `sync 0b0011` names e1, but e1's own
    # mask 0b0101 names engine 2, which does not exist; e0 is released, e1 never is
    c = two([SYS(4, 3), HALT], [SYS(4, 5), HALT])
    run(c, 30)
    assert [r["pc"] for r in retires(c, 0)][:2] == [0, 1]
    assert not retires(c, 1) and c.engines[1].arrival


def test_sync_halted_engine_has_not_arrived():
    # 8 / Q23 (lockstep seeds 4271486750, 4166433136): e1 waits at `sync 0b0110` (engine 2 does
    # not exist). Halting e1 clears its arrival, so e0's `sync 0b0010` (only e1) waits; on
    # resume e1 re-attempts its sync, arrives again, and e0 is released.
    c = two([NOP(ds=9), SYS(4, 2), HALT], [SYS(4, 6), HALT])
    run(c, 4)
    assert c.engines[1].arrival
    c.write_reg(R.eng(1, "DBG"), 1)
    run(c, 30)
    assert not c.engines[1].arrival and c.engines[0].arrival
    assert [r["pc"] for r in retires(c, 0)] == [0]
    c.write_reg(R.eng(1, "DBG"), 0)
    run(c, 6)
    assert c.engines[1].arrival and [r["pc"] for r in retires(c, 0)][:2] == [0, 1]


def test_sync_repeated_barriers_stay_in_lockstep():
    c = two([SYS(4, 3), NOP(ds=2)], [SYS(4, 3), NOP()], 1, 1)
    for e in (0, 1):
        c.write_reg(R.eng(e, "WRAP"), R.wrap(top=1))
    run(c, 40)
    s0 = [r["cycle"] for r in retires(c, 0) if r["pc"] == 0]
    s1 = [r["cycle"] for r in retires(c, 1) if r["pc"] == 0]
    assert s0[:5] == s1[:5]
    assert s0[1] - s0[0] == 5        # 3 ticks of work + 1 arrival cycle + 1 release cycle


# ---------------------------------------------------------------- IRQ between engines
def test_irq_handshake_between_engines():
    c = two([IRQ(3, 2), SET(1, 1), HALT], [NOP(ds=4), IRQ(0, 2), WAIT(0, 2, 2), HALT])
    run(c, 12)
    assert retire_cycles(c, 0)[0] == 6                      # flag set in cycle 5
    assert retire_cycles(c, 1)[2] == 7                      # sees take's clear in cycle 7
