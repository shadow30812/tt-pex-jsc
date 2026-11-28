"""Per-opcode directed tests: pexsim vs expectations computed by hand from docs/isa.md.

Programs are hand-encoded with helpers.W (isa.md 4.2 / 5.1), not with pexasm.
Unless stated, engine 0 runs with CLKDIV 1, so it ticks every cycle from cycle 0.
"""

import pytest

from helpers import (ALU, CRC, IN, IRQ, JMP, JMPF, LDX, LDY, MOV, NOP, OUT, PULL, PUSH, SET, SYS,
                     TMR, WAIT, W, go, owner, retire_cycles, retires, run, setup)
from pexsim import regs as R

HALT = SYS(1)


def eng(c, e=0):
    return c.engines[e]


def halted_after(prog, n=40, **regs):
    c = setup(prog, **regs)
    run(c, n)
    return c


# ---------------------------------------------------------------- 5.2 JMP
def test_jmp_always_and_no_extra_ticks():
    # 5.2 cc=0; 4.3 jumps take no extra ticks
    c = halted_after([JMP(0, 2), HALT, NOP(), HALT], n=5)
    assert [r["pc"] for r in retires(c)] == [0, 2, 3]
    assert retire_cycles(c) == [0, 1, 2]


def test_jmp_x_dec_loop_runs_8_times():
    # 5.2 / D5: "set x, 7 followed by a jmp x-- loop runs the body 8 times"
    c = halted_after([SET(1, 7), NOP(), JMP(2, 1), HALT], n=40)
    body = [r for r in retires(c) if r["pc"] == 1]
    assert len(body) == 8
    assert eng(c).x == 0xFFFF          # decrements on the final (not-taken) test too
    assert eng(c).halted


def test_jmp_not_x():
    # 5.2 cc=1: taken if X == 0, no decrement
    c = halted_after([JMP(1, 3), HALT, HALT, SET(1, 1), JMP(1, 1), HALT], n=10)
    pcs = [r["pc"] for r in retires(c)]
    assert pcs == [0, 3, 4, 5]          # x==0 -> taken to 3; x==1 -> falls through to 5
    assert eng(c).x == 1


def test_jmp_y_dec():
    # 5.2 cc=3: taken if Y != 0, Y = Y - 1 in every case
    c = halted_after([SET(2, 2), JMP(3, 1), HALT], n=10)
    taken = [r["next_pc"] for r in retires(c) if r["pc"] == 1]
    assert taken == [1, 1, 2]
    assert eng(c).y == 0xFFFF


# ---------------------------------------------------------------- 5.3 JMPF
@pytest.mark.parametrize("setup_words,cc,taken", [
    ([], 0, True),                                  # Y == 0
    ([SET(2, 1)], 0, False),
    ([SET(1, 1)], 1, True),                         # X != Y
    ([], 1, False),
    ([SET(4, 1)], 3, True),                         # FLAG
    ([], 3, False),
])
def test_jmpf_conditions(setup_words, cc, taken):
    prog = setup_words + [JMPF(cc, 10)]
    c = halted_after(prog + [HALT] * (10 - len(prog)) + [HALT], n=6)
    r = [r for r in retires(c) if r["pc"] == len(setup_words)][0]
    assert r["next_pc"] == (10 if taken else len(setup_words) + 1)


def test_jmpf_does_not_change_flag():
    c = halted_after([SET(4, 1), JMPF(3, 2), HALT], n=4)
    assert eng(c).flag == 1


def test_jmpf_pin_sees_pad_two_cycles_late():
    # 5.3 cc=2 uses EXECCTRL.jmp_pin with input latency (6, 10.2): engine reads raw(c-2)
    for rise, taken in ((0, True), (1, False)):
        c = setup([NOP(), NOP(), JMPF(2, 5), HALT, HALT, HALT],
                  EXECCTRL=R.execctrl(jmp_pin=3))
        for cyc in range(6):
            c.step(0, 0x08 if cyc >= rise else 0)
        r = [r for r in retires(c) if r["pc"] == 2][0]
        assert r["cycle"] == 2
        assert r["next_pc"] == (5 if taken else 3)


# ---------------------------------------------------------------- 5.4 WAIT
def test_wait_gpio_latency():
    # 5.4 src 0 + 6: pad raised in cycle 5 is seen by the engine in cycle 7
    c = setup([WAIT(1, 0, 0), HALT])
    for cyc in range(12):
        c.step(0, 1 if cyc >= 5 else 0)
    assert retire_cycles(c)[0] == 7
    assert retires(c)[0]["flag"] == 0               # condition met: FLAG = 0


def test_wait_in_window_wraps_mod_24():
    # 5.4 src 1: G[IN_BASE + idx]; 1: pin indices wrap modulo 24. in_base 20 + 6 = G2.
    c = setup([WAIT(1, 1, 6), HALT], PINCTRL0=R.pinctrl0(in_base=20))
    for cyc in range(8):
        c.step(0, 0x04 if cyc >= 3 else 0)
    assert retire_cycles(c)[0] == 5


def test_wait_irq_flag():
    # 5.4 src 2: engine 1 sets IRQ flag 3 in cycle 0, engine 0 sees it in cycle 1
    c = setup([WAIT(1, 2, 3), HALT], start=False)
    setup([IRQ(0, 3), HALT], e=1, chip=c, start=False)
    go(c, 0, 1)
    run(c, 4)
    assert retire_cycles(c, 0)[0] == 1


def test_wait_event_tx_not_empty():
    # 5.4 src 3 idx 1: own TX FIFO empty. Host pushes after 3 cycles -> visible in cycle 3.
    c = setup([WAIT(0, 3, 1), HALT])
    run(c, 3)
    c.write_reg(R.eng(0, "TXFIFO"), 0x1234)
    run(c, 3)
    assert retire_cycles(c)[0] == 3


def test_wait_event_pin_change_vs_snap():
    # 5.4 event 2: IN window[7:0] != snap; 5.16 snap
    c = setup([SYS(3), WAIT(1, 3, 2), HALT])
    for cyc in range(10):
        c.step(0, 1 if cyc >= 4 else 0)
    assert retire_cycles(c)[:2] == [0, 6]


def test_wait_timeout_sets_flag():
    # 5.4 D6 + 7: tmr start 5 in cycle 0 -> expire pulse in cycle 5; WAIT retires with FLAG=1
    c = setup([TMR(2, 5), WAIT(1, 0, 0), HALT])
    run(c, 10)
    r = retires(c)[1]
    assert (r["cycle"], r["flag"]) == (5, 1)


def test_wait_timeout_with_prescale():
    # 7: decrement every PRESCALE+1 cycles -> pulse 5 * 3 = 15 cycles after the start
    c = setup([TMR(2, 5), WAIT(1, 0, 0), HALT], TMR_PRESCALE=2)
    run(c, 20)
    assert retires(c)[1]["cycle"] == 15
    assert retires(c)[1]["flag"] == 1


def test_wait_stale_expired_does_not_timeout():
    # D6: a stale expired timer can't make later WAITs fail instantly
    c = setup([TMR(2, 1), NOP(ds=3), WAIT(1, 0, 0), HALT])
    run(c, 20)
    assert len(retires(c)) == 2 and not eng(c).halted


@pytest.mark.parametrize("src,idx", [(0, 24), (0, 31), (1, 24), (2, 8), (3, 3), (3, 31)])
def test_wait_reserved_traps(src, idx):
    c = halted_after([WAIT(1, src, idx)], n=3)
    assert eng(c).trapped and eng(c).pc == 0 and not retires(c)


# ---------------------------------------------------------------- 5.5 IN
def test_in_shift_left_and_right():
    # 5.5: left ISR = (ISR << n) | s ; right ISR = (ISR >> n) | (s << (16 - n))
    c = halted_after([SET(1, 0x16), IN(1, 4), IN(1, 4), HALT], n=5)
    assert (eng(c).isr, eng(c).isr_cnt) == (0x66, 8)
    c = halted_after([SET(1, 0x16), IN(1, 4), IN(1, 4), HALT], n=5,
                     SHIFTCTRL=R.shiftctrl(in_right=1))
    assert eng(c).isr == 0x6600


def test_in_count_saturates_and_n0_is_16():
    # 5.5 isr_cnt = min(16, isr_cnt + n); 1: n = 0 means 16
    c = halted_after([IN(3, 0), IN(3, 5), HALT], n=4)
    assert eng(c).isr_cnt == 16


@pytest.mark.parametrize("src,expect", [(1, 0x5), (2, 0xA), (3, 0), (6, 0x3), (7, 0xC)])
def test_in_sources(src, expect):
    # 5.5 src 1 X, 2 Y, 3 zeros, 6 ISR, 7 OSR (4 bits each)
    c = setup([IN(src, 4), HALT], start=False)
    for name, v in (("X", 0x15), ("Y", 0x2A), ("ISR", 0x3), ("OSR", 0x4C)):
        c.write_reg(R.eng(0, name), v)
    go(c, 0)
    run(c, 3)
    assert eng(c).isr == ((0x3 << 4) | expect) & 0xFFFF


def test_in_tstamp():
    # 5.5 src 5 TSTAMP: free-running cycle counter (Q: value = cycle number)
    c = halted_after([NOP(), NOP(), IN(5, 0), HALT], n=4)
    assert eng(c).isr == 2


def test_in_pins_window():
    c = setup([NOP(), NOP(), IN(0, 4), HALT], PINCTRL0=R.pinctrl0(in_base=0))
    run(c, 4, uio_in=0b1010)
    assert eng(c).isr == 0b1010


def test_in_autopush_and_full_block():
    # 5.5 autopush at threshold; blocks before shifting when the RX FIFO is full
    c = setup([SET(1, 0x1F), IN(1, 8), JMP(0, 1)],
              SHIFTCTRL=R.shiftctrl(push_thresh=8, autopush=1))
    run(c, 12)
    e = eng(c)
    assert e.rxfifo == [0x1F] * 4
    assert (e.isr, e.isr_cnt, e.pc) == (0, 0, 1)     # 5th IN blocked before shifting
    n = len(retires(c))
    run(c, 3)
    assert len(retires(c)) == n
    assert c.read_reg(R.eng(0, "RXFIFO")) == 0x1F
    run(c, 2)
    assert len(retires(c)) > n and e.rxfifo == [0x1F] * 4


def test_in_autopush_chain_out():
    # 5.5: with SHIFTCTRL.chain_out the push goes to engine (e+1)'s TX FIFO
    c = setup([SET(1, 9), IN(1, 4), HALT],
              SHIFTCTRL=R.shiftctrl(push_thresh=4, autopush=1, chain_out=1))
    run(c, 4)
    assert eng(c, 1).txfifo == [9] and eng(c).rxfifo == []


# ---------------------------------------------------------------- 5.6 OUT
def test_out_autopull_first_out_refills_D1():
    # D1: osr_cnt resets to 16, so the first autopull OUT refills immediately (D7)
    c = setup([OUT(1, 4), HALT], SHIFTCTRL=R.shiftctrl(pull_thresh=16, autopull=1))
    c.write_reg(R.eng(0, "TXFIFO"), 0xABCD)
    run(c, 3)
    e = eng(c)
    assert (e.x, e.osr, e.osr_cnt) == (0xA, 0xBCD0, 4)


def test_out_autopull_right():
    c = setup([OUT(1, 4), HALT], SHIFTCTRL=R.shiftctrl(autopull=1, out_right=1))
    c.write_reg(R.eng(0, "TXFIFO"), 0xABCD)
    run(c, 3)
    assert (eng(c).x, eng(c).osr) == (0xD, 0x0ABC)


def test_out_autopull_blocks_when_empty():
    c = setup([OUT(1, 4), HALT], SHIFTCTRL=R.shiftctrl(autopull=1))
    run(c, 5)
    assert not retires(c)
    c.write_reg(R.eng(0, "TXFIFO"), 0x7000)
    run(c, 2)
    assert retire_cycles(c)[0] == 5 and eng(c).x == 7


def test_out_no_refill_below_threshold():
    # 5.6: refill only if osr_cnt >= pull_thresh at the attempt
    c = setup([OUT(1, 4), OUT(2, 4), HALT], SHIFTCTRL=R.shiftctrl(pull_thresh=8, autopull=1))
    c.write_reg(R.eng(0, "TXFIFO"), 0x1234)
    c.write_reg(R.eng(0, "TXFIFO"), 0x5678)
    run(c, 4)
    assert (eng(c).x, eng(c).y, eng(c).txfifo) == (1, 2, [0x5678])


def osr_prog(prog, osr, **regs):
    c = setup(prog, start=False, **regs)
    c.write_reg(R.eng(0, "OSR"), osr)
    go(c, 0)
    run(c, len(prog) + 2)
    return c


def test_out_without_autopull_and_count_saturation():
    c = osr_prog([OUT(2, 8), HALT], 0x1234)
    assert (eng(c).y, eng(c).osr, eng(c).osr_cnt) == (0x12, 0x3400, 16)


def test_out_pc_is_a_jump():
    c = osr_prog([OUT(6, 4), HALT, HALT, HALT, HALT, HALT], 0x0005,
                 SHIFTCTRL=R.shiftctrl(out_right=1))
    assert retires(c)[0]["next_pc"] == 5


def test_out_isr_sets_isr_cnt_n():
    c = osr_prog([OUT(7, 3), HALT], 0xFFFF, SHIFTCTRL=R.shiftctrl(out_right=1))
    assert (eng(c).isr, eng(c).isr_cnt) == (7, 3)


def test_out_pins_zero_extended_window():
    # 5.6 dst 0: for i < OUT_COUNT pin_out[OUT_BASE+i] = d[i], d zero-extended
    c = setup([SET(0, 7), OUT(0, 1), HALT], start=False,
              PINCTRL0=R.pinctrl0(out_base=13, out_count=3),
              PINCTRL1=R.pinctrl1(set_base=13, set_count=3),
              SHIFTCTRL=R.shiftctrl(out_right=1))
    c.write_reg(R.eng(0, "OSR"), 0x0001)
    go(c, 0)
    run(c, 4)
    assert (eng(c).pin_out >> 13) & 7 == 0b001


def test_out_pindirs_and_null():
    c = osr_prog([OUT(5, 2), OUT(3, 2), HALT], 0x0003 | 0xC,
                 PINCTRL0=R.pinctrl0(out_base=4, out_count=2), SHIFTCTRL=R.shiftctrl(out_right=1))
    assert (eng(c).pin_dir >> 4) & 3 == 3 and eng(c).pin_out == 0
    assert eng(c).osr == 0


# ---------------------------------------------------------------- 5.7 PUSH / PULL
def test_push_moves_data_flag0():
    c = halted_after([SET(4, 1), SET(1, 5), IN(1, 4), PUSH(), HALT], n=6)
    e = eng(c)
    assert e.rxfifo == [5] and (e.isr, e.isr_cnt, e.flag) == (0, 0, 0)


def test_push_iffull_skip_leaves_flag():
    # D8: skipped by ifc -> FLAG unchanged
    c = halted_after([SET(4, 1), IN(3, 4), PUSH(ifc=1), HALT], n=5,
                     SHIFTCTRL=R.shiftctrl(push_thresh=8))
    assert eng(c).rxfifo == [] and eng(c).flag == 1 and eng(c).isr_cnt == 4


def test_push_noblock_full_sets_flag():
    c = halted_after([PUSH(), PUSH(), PUSH(), PUSH(), SET(1, 3), IN(1, 2), PUSH(blk=0), HALT],
                     n=10)
    e = eng(c)
    assert len(e.rxfifo) == 4 and e.flag == 1 and (e.isr, e.isr_cnt) == (3, 2)


def test_push_block_waits_for_room():
    c = halted_after([PUSH()] * 5 + [HALT], n=8)
    assert eng(c).pc == 4 and len(retires(c)) == 4
    c.read_reg(R.eng(0, "RXFIFO"))
    run(c, 3)
    assert eng(c).halted and len(retires(c)) == 6


def test_push_chain():
    c = halted_after([SET(1, 9), IN(1, 4), PUSH(chain=1), HALT], n=5)
    assert eng(c, 1).txfifo == [9]


def test_pull_noblock_empty_sets_flag_and_ifempty():
    c = halted_after([PULL(blk=0), HALT], n=3)
    assert eng(c).flag == 1 and eng(c).osr_cnt == 16
    c = setup([PULL(ifc=1), HALT], SHIFTCTRL=R.shiftctrl(pull_thresh=8), start=False)
    c.write_reg(R.eng(0, "OSR"), 1)
    c.engines[0].osr_cnt = 4            # below threshold
    c.write_reg(R.eng(0, "TXFIFO"), 0x55)
    go(c, 0)
    run(c, 3)
    assert eng(c).txfifo == [0x55] and eng(c).osr == 1


def test_pull_moves_data():
    c = setup([PULL(), HALT])
    run(c, 2)
    assert not retires(c)
    c.write_reg(R.eng(0, "TXFIFO"), 0xBEEF)
    run(c, 3)
    e = eng(c)
    assert (e.osr, e.osr_cnt, e.flag) == (0xBEEF, 0, 0) and retire_cycles(c)[0] == 2


@pytest.mark.parametrize("word", [W(5, 0x80 | 0x10), W(5, 0x21), W(5, 0x28)])
def test_push_pull_reserved_bits_trap(word):
    # 5.1: non-zero bits in fields marked 0 trap; 5.7 PULL chain must be 0
    c = halted_after([word], n=3)
    assert eng(c).trapped


# ---------------------------------------------------------------- 5.8 MOV
@pytest.mark.parametrize("op,expect", [(0, 0x1234), (1, 0xEDCB), (2, 0x2C48), (3, 0x3412)])
def test_mov_ops(op, expect):
    c = halted_after([LDY(0x12), LDY(0x34), MOV(1, op, 2), HALT], n=5)
    assert eng(c).x == expect


def test_mov_flag_isr_osr_counts():
    c = halted_after([SET(1, 2), MOV(3, 0, 1), MOV(5, 0, 1), MOV(6, 0, 1), HALT], n=6)
    e = eng(c)
    assert (e.flag, e.isr, e.isr_cnt, e.osr, e.osr_cnt) == (1, 2, 0, 2, 0)
    c = halted_after([MOV(3, 0, 3), HALT], n=3)
    assert eng(c).flag == 0


def test_mov_pc_low_bits():
    c = halted_after([LDX(0xFF), LDX(0xC5), MOV(4, 0, 1), HALT, HALT, HALT], n=5)
    assert retires(c)[2]["next_pc"] == 0xC5 & 63


def test_mov_status_word():
    # 5.8 STATUS: [2:0] TX level, [5:3] RX level, [6] TX empty, [7] RX full, [8] FLAG
    c = setup([SET(4, 1), MOV(1, 0, 4), PUSH(), PUSH(), PUSH(), PUSH(), MOV(2, 0, 4), HALT])
    c.write_reg(R.eng(0, "TXFIFO"), 1)
    c.write_reg(R.eng(0, "TXFIFO"), 2)
    run(c, 9)
    assert eng(c).x == 2 | 1 << 8
    assert eng(c).y == 2 | 4 << 3 | 1 << 7          # PUSH moved data: FLAG = 0
    c = halted_after([MOV(1, 0, 4), HALT], n=3)
    assert eng(c).x == 1 << 6


def test_mov_pins_and_pindirs_use_out_window():
    c = halted_after([SET(1, 0x15), MOV(0, 0, 1), MOV(7, 1, 3), HALT], n=5,
                     PINCTRL0=R.pinctrl0(out_base=2, out_count=4))
    assert (eng(c).pin_out >> 2) & 0xF == 0x5
    assert (eng(c).pin_dir >> 2) & 0xF == 0xF and eng(c).pin_dir & ~(0xF << 2) == 0


def test_mov_pins_source_is_16_bit_in_window():
    c = setup([NOP(), NOP(), MOV(1, 0, 0), HALT], PINCTRL0=R.pinctrl0(in_base=4))
    run(c, 4, ui_in=0xF8, uio_in=0xF0)   # G4-G7 = 1, G8-G12 = 1
    assert eng(c).x == 0x1FF               # G4..G12 -> bits 0..8; G13+ (outputs) read 0


# ---------------------------------------------------------------- 5.9 SET
def test_set_pins_wraps_and_pindirs_flag():
    c = halted_after([SET(0, 0b101), SET(3, 0b11), SET(4, 3), HALT], n=5,
                     PINCTRL1=R.pinctrl1(set_base=22, set_count=3))
    e = eng(c)
    assert e.pin_out == (1 << 22) | (1 << 0)
    assert e.pin_dir == (1 << 22) | (1 << 23)
    assert e.flag == 1


def test_set_x_y_zero_extended():
    c = halted_after([LDX(0xFF), LDX(0xFF), SET(1, 31), SET(2, 17), HALT], n=6)
    assert (eng(c).x, eng(c).y) == (31, 17)


@pytest.mark.parametrize("dst", [5, 6, 7])
def test_set_reserved_dst_traps(dst):
    c = halted_after([SET(dst, 1)], n=2)
    assert eng(c).trapped


# ---------------------------------------------------------------- 5.10 LDX / LDY
def test_ldx_ldy_16bit_constants():
    c = halted_after([LDX(0x12), LDX(0x34), LDY(0xAB), LDY(0xCD), LDY(0xEF), HALT], n=7)
    assert (eng(c).x, eng(c).y) == (0x1234, 0xCDEF)


# ---------------------------------------------------------------- 5.11 ALU
@pytest.mark.parametrize("op,r,arg,x,y,flag", [
    (0, 0, 7, 12, 3, 0),          # X = X + 7
    (1, 0, 5, 0, 3, 1),           # X = X - 5 -> 0, FLAG = 1
    (1, 1, 4, 5, 0xFFFF, 0),      # Y = 3 - 4 wraps
    (2, 0, 0, 8, 3, 0),           # X + Y
    (3, 0, 0, 2, 3, 0),           # X = X - Y
    (3, 1, 0, 5, 0xFFFE, 0),      # Y = Y - X
    (4, 0, 0, 6, 3, 0),           # X ^ Y
    (5, 0, 0, 1, 3, 0),           # X & Y
    (5, 1, 0, 5, 1, 0),           # Y & X
    (6, 0, 4, 0x50, 3, 0),        # X << 4
    (7, 0, 2, 1, 3, 0),           # X >> 2
    (7, 1, 2, 5, 0, 1),           # Y >> 2 = 0, FLAG = 1
])
def test_alu(op, r, arg, x, y, flag):
    c = halted_after([SET(1, 5), SET(2, 3), ALU(op, r, arg), HALT], n=5)
    assert (eng(c).x, eng(c).y, eng(c).flag) == (x, y, flag)


def test_alu_shift_out_of_16_bits():
    c = halted_after([LDX(0x80), LDX(0x01), ALU(6, 0, 15), HALT], n=5)
    assert (eng(c).x, eng(c).flag) == (0x8000, 0)


@pytest.mark.parametrize("op", [2, 3, 4, 5])
def test_alu_register_ops_need_arg0(op):
    c = halted_after([ALU(op, 0, 1)], n=2)
    assert eng(c).trapped


# ---------------------------------------------------------------- 5.12 CRC
def test_crc_feed_msb_first_and_queue_timing():
    # 5.12 feed queues X[k-1] first; 11: one queued bit consumed per cycle
    c = setup([SET(1, 0b1011), CRC(1, 4), HALT])
    run(c, 2)
    assert list(eng(c).crc.queue) == [1, 0, 1, 1]
    run(c, 1)
    assert list(eng(c).crc.queue) == [0, 1, 1]


@pytest.mark.parametrize("arg", [0, 17, 31])
def test_crc_feed_width_traps(arg):
    c = halted_after([CRC(1, arg)], n=2)
    assert eng(c).trapped


@pytest.mark.parametrize("op", [4, 5, 6, 7])
def test_crc_reserved_ops_trap(op):
    c = halted_after([CRC(op)], n=2)
    assert eng(c).trapped


def test_crc_preset_init_and_cfg_readback():
    # 5.12 preset 1 = CRC-16/USB (11): W 16, refout, INIT all ones, XOROUT all ones
    c = halted_after([CRC(3, 1), CRC(0), HALT], n=4)
    assert c.read_reg(R.eng(0, "CRC_CFG")) == 15 | 1 << 5 | 1 << 6 | 1 << 7
    assert c.read_reg(R.eng(0, "CRC_POLY_LO")) == 0x8005
    assert c.read_reg(R.eng(0, "CRC_RESID_LO")) == 0x800D
    assert eng(c).crc.R == 0xFFFF


def test_crc_ops_block_while_queue_busy_and_mov_crc():
    # 5.12 init/check/preset and 5.8 MOV src CRC block while the queue is not empty
    c = halted_after([SET(1, 0xFF & 31), CRC(1, 8), MOV(2, 0, 5), HALT], n=20)
    # feed retires in cycle 1; 8 bits consumed in cycles 2..9; MOV retires in cycle 10
    assert retire_cycles(c)[2] == 10


def test_crc_check_flag():
    c = setup([CRC(2), HALT], start=False)
    c.write_reg(R.eng(0, "CRC_RESID_LO"), 0)
    go(c, 0)
    run(c, 2)
    assert eng(c).flag == 1           # R = 0 after reset == RESID 0


# ---------------------------------------------------------------- 5.13 IRQ
def test_irq_set_clear_visible_next_cycle():
    c = setup([IRQ(0, 2), IRQ(1, 2), HALT])
    run(c, 1)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 4
    run(c, 1)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0


@pytest.mark.parametrize("e,idx,expect", [(0, 1, 1), (1, 1, 2), (1, 3, 0), (1, 7, 4), (1, 5, 6)])
def test_irq_rel(e, idx, expect):
    # 5.13 idx' = ((idx + e) mod 4) | (idx & 4)
    c = setup([IRQ(0, idx, rel=1), HALT], e=e)
    run(c, 2)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1 << expect


def test_irq_set_wait_retires_when_cleared():
    # mode 2: first attempt sets the flag, retires once it reads 0
    c = setup([IRQ(2, 0), HALT])
    run(c, 5)
    assert not retires(c) and c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1
    c.write_reg(R.GLOBAL["IRQ_FLAGS"], 1)          # host w1c after cycle 4
    run(c, 2)
    assert retire_cycles(c)[0] == 5


def test_irq_take_and_set_wins():
    # mode 3 take; "If an engine sets and something else clears the same flag in one cycle,
    # set wins."
    c = setup([IRQ(3, 1), HALT], start=False)
    setup([NOP(ds=2), IRQ(0, 1), IRQ(0, 5), HALT], e=1, chip=c, start=False)
    go(c, 0, 1)
    run(c, 6)
    assert retire_cycles(c, 0)[0] == 4             # flag set in cycle 3, seen in cycle 4
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1 << 5
    c2 = setup([IRQ(0, 6), HALT], start=False)
    setup([IRQ(1, 6), HALT], e=1, chip=c2, start=False)
    go(c2, 0, 1)
    run(c2, 2)
    assert c2.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1 << 6


def test_irq_host_clear_same_edge_set_wins():
    c = setup([IRQ(0, 0), HALT])
    run(c, 1)
    c.write_reg(R.GLOBAL["IRQ_FLAGS"], 0xFF)       # same edge as the engine's set
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 1
    run(c, 1)
    c.write_reg(R.GLOBAL["IRQ_FLAGS"], 0xFF)
    assert c.read_reg(R.GLOBAL["IRQ_FLAGS"]) == 0


def test_irq_reserved_bits_trap():
    c = halted_after([W(0xC, 0x08)], n=2)
    assert eng(c).trapped


# ---------------------------------------------------------------- 5.14 TMR
def test_tmr_reload_stop_and_start_zero():
    # 5.14 start from TMR_RELOAD0; stop keeps expired; start with 0 -> expired at once
    c = setup([TMR(0), MOV(1, 0, 4), TMR(3), MOV(2, 0, 4), TMR(2, 0), MOV(1, 0, 4), HALT],
              TMR_RELOAD0=100)
    run(c, 8)
    assert eng(c).y & (3 << 9) == 0                # stopped, not expired
    assert eng(c).x & (3 << 9) == 1 << 10          # expired, not running
    c = setup([TMR(1), MOV(1, 0, 4), NOP(ds=4), MOV(2, 0, 4), HALT], TMR_RELOAD1=3)
    run(c, 10)
    assert eng(c).x & (3 << 9) == 1 << 9           # running
    assert eng(c).y & (3 << 9) == 1 << 10          # expired after 3 cycles


# ---------------------------------------------------------------- 5.16 SYS
def test_sys_halt_retires_then_halts():
    c = halted_after([NOP(), HALT, NOP()], n=5)
    e = eng(c)
    assert e.halted and e.pc == 2 and len(retires(c)) == 2
    st = c.read_reg(R.GLOBAL["STATUS"])
    assert st & 1 and not st & (1 << 4)
    assert c.read_reg(R.eng(0, "DBG")) & 1


def test_sys_bkpt_sets_status_bkpt():
    c = halted_after([SYS(2), NOP()], n=3)
    assert eng(c).halted and eng(c).pc == 1
    assert c.read_reg(R.GLOBAL["STATUS"]) & (1 << 4)


def test_sys_snap():
    c = setup([SYS(3), HALT], PINCTRL0=R.pinctrl0(in_base=1))
    run(c, 4, uio_in=0x0F)                       # snap in cycle 0 sees pins still 0
    c2 = setup([NOP(), NOP(), SYS(3), HALT], PINCTRL0=R.pinctrl0(in_base=1))
    run(c2, 5, uio_in=0x0F)
    assert eng(c).snap == 0 and eng(c2).snap == 0x07


@pytest.mark.parametrize("word", [SYS(5), SYS(6), SYS(7), W(0xE, 0), W(0xE, 0x55),
                                  IN(4, 1), OUT(4, 1)])
def test_reserved_and_codec_trap(word):
    # 5.1, 5.15, 5.16, 9: trap = no execute, halt with PC on it, STATUS.trap
    c = halted_after([NOP(), word, NOP()], n=4)
    e = eng(c)
    assert e.trapped and e.halted and e.pc == 1 and len(retires(c)) == 1
    assert c.read_reg(R.GLOBAL["STATUS"]) & (1 << 8)
