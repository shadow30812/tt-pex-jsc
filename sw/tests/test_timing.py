"""Timing tests: issue/delay (isa.md 4), divider (3), side-set (4.2), visibility (4.1),
pin subsystem latency and features (6, 10)."""

import pytest

from helpers import (IN, IRQ, JMP, MOV, NOP, OUT, PULL, SET, SYS, WAIT, go, owner, retire_cycles,
                     retires, run, setup, uo_bit)
from pexsim import Chip
from pexsim import regs as R

HALT = SYS(1)


# ---------------------------------------------------------------- 4: 1 + D ticks, wrap
def test_occupancy_is_1_plus_D():
    # 4: a non-blocking instruction with delay D occupies exactly 1 + D ticks
    c = setup([NOP(ds=3), NOP(), NOP(ds=2)], WRAP=R.wrap(top=2, bottom=0))
    run(c, 14)
    assert retire_cycles(c) == [0, 4, 5, 8, 12, 13]


def test_max_delay_15_without_side_set():
    c = setup([NOP(ds=15), NOP()], WRAP=R.wrap(top=1))
    run(c, 20)
    assert retire_cycles(c)[:3] == [0, 16, 17]


def test_wrap_and_jump_priority():
    # 4.3: taken jump beats wrap; at WRAP.top a not-taken jump wraps
    c = setup([NOP(), NOP(), HALT], WRAP=R.wrap(top=1, bottom=0))
    run(c, 6)
    assert [r["pc"] for r in retires(c)] == [0, 1, 0, 1, 0, 1]
    c = setup([NOP(), JMP(0, 3), HALT, HALT], WRAP=R.wrap(top=1, bottom=0))
    run(c, 4)
    assert retires(c)[1]["next_pc"] == 3
    c = setup([SET(1, 0), JMP(2, 3), HALT, HALT], WRAP=R.wrap(top=1, bottom=0))
    run(c, 3)
    assert retires(c)[1]["next_pc"] == 0


def test_pc_wraps_mod_imem_depth():
    c = setup([NOP()] * 64)
    run(c, 65)
    assert retires(c)[63]["next_pc"] == 0 and retires(c)[64]["pc"] == 0


def test_blocked_instruction_retires_on_first_free_tick_then_delay():
    # 4: blocked -> retires on the first tick its condition is false; delay starts after
    c = setup([PULL(ds=2), NOP()], CLKDIV_INT=3)
    run(c, 4)                                   # ticks at 0, 3
    c.write_reg(R.eng(0, "TXFIFO"), 1)          # visible from cycle 4; next tick is 6
    run(c, 14)
    assert retire_cycles(c)[:2] == [6, 15]      # delay ticks 9, 12; NOP at 15


# ---------------------------------------------------------------- 3: divider
@pytest.mark.parametrize("div_int,frac,expect", [
    (1, 0, [0, 1, 2, 3, 4, 5]),
    (0, 0, [0, 1, 2, 3, 4, 5]),                 # 0 is treated as 1
    (3, 0, [0, 3, 6, 9, 12, 15]),
    (1, 128, [0, 1, 3, 4, 6, 7]),               # mean 1.5
    (2, 64, [0, 2, 4, 6, 9, 11, 13, 15, 18]),   # mean 2.25, spacings INT or INT + 1
])
def test_divider_tick_pattern(div_int, frac, expect):
    c = setup([NOP()], WRAP=R.wrap(top=0), CLKDIV_INT=div_int, CLKDIV_FRAC=frac)
    run(c, expect[-1] + 1)
    assert retire_cycles(c) == expect


def test_divider_mean_rate_fractional():
    c = setup([NOP()], WRAP=R.wrap(top=0), CLKDIV_INT=3, CLKDIV_FRAC=77)
    run(c, 3000)
    cyc = retire_cycles(c)
    gaps = {b - a for a, b in zip(cyc, cyc[1:])}
    assert gaps == {3, 4}
    mean = (cyc[-1] - cyc[0]) / (len(cyc) - 1)
    assert abs(mean - (3 + 77 / 256)) < 0.01


def test_delay_counts_ticks_not_cycles():
    c = setup([NOP(ds=1), NOP()], CLKDIV_INT=2, WRAP=R.wrap(top=1))
    run(c, 7)
    assert retire_cycles(c)[:2] == [0, 4]


def test_div_restart_aligns_phases():
    # 3: CTRL.div_restart clears every engine's divider in the same cycle
    c = setup([NOP()], WRAP=R.wrap(top=0), CLKDIV_INT=4)
    setup([NOP()], e=1, chip=c, WRAP=R.wrap(top=0), CLKDIV_INT=4, start=False)
    run(c, 2)
    go(c, 1)
    run(c, 5)
    assert retire_cycles(c, 0)[:2] == [0, 4] and retire_cycles(c, 1)[:2] == [2, 6]
    c.write_reg(R.GLOBAL["CTRL"], 0x3 | 1 << 10)
    run(c, 5)
    assert retire_cycles(c, 0)[-2:] == retire_cycles(c, 1)[-2:] == [7, 11]


def test_restart_clears_divider_phase():
    # 9: restart clears the divider phase -> next tick on the next enabled cycle
    c = setup([NOP()], WRAP=R.wrap(top=0), CLKDIV_INT=5)
    run(c, 2)
    c.write_reg(R.GLOBAL["CTRL"], 0x1 | 1 << 4)
    run(c, 6)
    assert retire_cycles(c) == [0, 2, 7]


# ---------------------------------------------------------------- 4.1/4.2 side-set + output latency
def _sideset_chip(prog, ss_count, ss_opt=0, ss_pindirs=0, **regs):
    c = setup(prog, start=False, EXECCTRL=R.execctrl(ss_count=ss_count, ss_opt=ss_opt,
                                                     ss_pindirs=ss_pindirs),
              PINCTRL1=R.pinctrl1(ss_base=13, set_base=13, set_count=1), **regs)
    for p in range(13, 19):
        owner(c, p, 2)
    go(c, 0)
    return c


def test_output_latency_c_plus_2_and_same_for_side_set():
    # 4.1 / D3: a pin written in cycle c reaches the pad in cycle c + 2, side-set and SET alike
    c = _sideset_chip([SET(0, 1, ds=0b0000), NOP(ds=0b1000), SYS(1, ds=0b1000)], ss_count=1,
                      PINCTRL0=0)
    c.write_reg(R.eng(0, "PINCTRL1"), R.pinctrl1(ss_base=14, set_base=13, set_count=1))
    outs = run(c, 5)
    assert uo_bit(outs, 2) == [0, 0, 1, 1, 1]       # SET pins in cycle 0 -> pad cycle 2
    assert uo_bit(outs, 3) == [0, 0, 0, 1, 1]       # side-set in cycle 1 -> pad cycle 3


def test_side_set_on_blocking_first_attempt():
    # 4: side-set is written on the first attempt even if the instruction then blocks
    c = _sideset_chip([PULL(ds=0b1100)], ss_count=2, ss_opt=1)
    outs = run(c, 4)
    assert not retires(c) and uo_bit(outs, 2) == [0, 0, 1, 1]


def test_side_set_wins_over_instruction():
    # 4.1: side-set and the instruction write the same pin -> side-set wins
    c = _sideset_chip([SET(0, 1, ds=0b1000), HALT], ss_count=2, ss_opt=1)
    run(c, 3)
    assert (c.engines[0].pin_out >> 13) & 1 == 0


def test_side_set_opt_disabled_and_delay_bits():
    # 4.2: ss_count = 2 with ss_opt: bit 11 enable, bit 10 value, delay = low 2 bits
    c = _sideset_chip([NOP(ds=0b0111), NOP(ds=0b1100)], ss_count=2, ss_opt=1,
                      WRAP=R.wrap(top=1))
    outs = run(c, 8)
    assert retire_cycles(c)[:3] == [0, 4, 5]
    assert uo_bit(outs, 2) == [0, 0, 0, 0, 0, 0, 1, 1]


def test_side_set_two_bits_lsb_at_base_and_pindirs():
    c = _sideset_chip([NOP(ds=0b1001), SYS(1, ds=0b1000)], ss_count=2)
    run(c, 3)
    assert (c.engines[0].pin_out >> 13) & 3 == 0b10
    c = _sideset_chip([NOP(ds=0b1000), SYS(1, ds=0b1000)], ss_count=1, ss_pindirs=1)
    run(c, 3)
    assert (c.engines[0].pin_dir >> 13) & 1 == 1 and c.engines[0].pin_out == 0


# ---------------------------------------------------------------- 6 / 10.2 inputs
def test_input_latency_two_cycles():
    c = setup([WAIT(1, 0, 9), HALT])                  # G9 = ui_in[4]
    for cyc in range(10):
        c.step(0x10 if cyc >= 3 else 0, 0)
    assert retire_cycles(c)[0] == 5


@pytest.mark.parametrize("code,L", [(1, 2), (2, 3), (3, 7)])
def test_input_filter_adds_L_cycles(code, L):
    c = setup([WAIT(1, 0, 0), HALT])
    c.write_reg(R.GLOBAL["PIN_FILT0"], code)
    for cyc in range(20):
        c.step(0, 1 if cyc >= 5 else 0)
    assert retire_cycles(c)[0] == 7 + L


def test_input_filter_rejects_short_glitch():
    c = setup([WAIT(1, 0, 0), HALT])
    c.write_reg(R.GLOBAL["PIN_FILT0"], 2)             # L = 3
    for cyc in range(30):
        c.step(0, 1 if 5 <= cyc < 7 else 0)            # 2-cycle glitch
    assert not retires(c)
    for cyc in range(10):
        c.step(0, 1 if cyc < 3 else 0)                 # 3 cycles: passes
    assert [r["pc"] for r in retires(c)] == [0, 1]


def test_gpio_in_register_is_synchronized():
    c = Chip()
    c.step(0, 0x81)
    assert c.read_reg(R.GLOBAL["GPIO_IN_LO"]) == 0
    c.step(0, 0x81)
    assert c.read_reg(R.GLOBAL["GPIO_IN_LO"]) == 0x81


def test_loopback_uio_and_ui():
    # 10.2: loopback G0-G7 = own output (out if oe, else 1); G8-G12 = uo_out[3+i]
    c = setup([SET(3, 1), SET(0, 0), WAIT(0, 0, 2), WAIT(1, 0, 3), SET(0, 1), WAIT(1, 0, 8),
               HALT], PINCTRL1=R.pinctrl1(set_base=2, set_count=1))
    owner(c, 2, 2)
    c.write_reg(R.GLOBAL["CTRL"], 1 | 1 << 8)
    run(c, 30, ui_in=0, uio_in=0)
    pcs = [r["pc"] for r in retires(c)]
    assert pcs[:4] == [0, 1, 2, 3]                    # G2 driven low seen; G3 undriven reads 1
    assert 5 not in pcs                               # G8 follows uo_out[3], still 0
    c2 = setup([SET(0, 1), WAIT(1, 0, 8), HALT], PINCTRL1=R.pinctrl1(set_base=14, set_count=1))
    owner(c2, 14, 2)
    c2.write_reg(R.GLOBAL["CTRL"], 1 | 1 << 8)
    run(c2, 10)
    # SET in cycle 0 -> uo_out[3] pad in cycle 2 -> engine sees G8 in cycle 4
    assert retire_cycles(c2)[1] == 4


def test_output_and_virtual_pins_read_back():
    # 10.2: G13-G23 read their own output register; G20 is virtual
    c = setup([SET(0, 1), WAIT(1, 0, 20), HALT], PINCTRL1=R.pinctrl1(set_base=20, set_count=1))
    owner(c, 20, 2)
    run(c, 10)
    assert retire_cycles(c)[1] == 4


# ---------------------------------------------------------------- 10.3 outputs
def test_owner_nobody_inversion_gpio():
    c = Chip()
    c.write_reg(R.GLOBAL["PIN_INV_LO"], 1 << 13)
    outs = run(c, 3)
    assert uo_bit(outs, 2) == [0, 0, 0]               # nobody: output 0 even if inverted
    owner(c, 13, 1)                                   # host GPIO, GPIO_OUT = 0, inverted
    outs = run(c, 2)
    assert uo_bit(outs, 2) == [0, 1]                  # registered once: 1 cycle after write
    c.write_reg(R.GLOBAL["GPIO_OUT_LO"], 1 << 13)
    outs = run(c, 2)
    assert uo_bit(outs, 2) == [1, 0]


def test_uio_push_pull_and_open_drain():
    c = Chip()
    owner(c, 0, 1)
    owner(c, 1, 1)
    c.write_reg(R.GLOBAL["GPIO_OUT_LO"], 0b01)
    c.write_reg(R.GLOBAL["GPIO_OE_LO"], 0b01)
    c.write_reg(R.GLOBAL["PIN_OD"], 0b10)
    run(c, 1)
    o = c.step()
    assert o["uio_out"] & 3 == 0b01                  # G0 push-pull drives 1; G1 OD -> out 0
    assert o["uio_oe"] & 3 == 0b11                   # G1 OD with val 0 -> oe = 1 (pull low)
    c.write_reg(R.GLOBAL["GPIO_OUT_LO"], 0b10)
    c.step()
    o = c.step()
    assert (o["uio_out"] & 3, o["uio_oe"] & 3) == (0b00, 0b01)


def test_engine_owner_uses_pin_dir():
    c = setup([SET(0, 1), SET(3, 1), HALT], PINCTRL1=R.pinctrl1(set_base=5, set_count=1))
    owner(c, 5, 2)
    outs = run(c, 5)
    assert [(o["uio_out"] >> 5 & 1, o["uio_oe"] >> 5 & 1) for o in outs] == [
        (0, 0), (0, 0), (1, 0), (1, 1), (1, 1)]


def test_owner_of_absent_engine_is_nobody():
    c = setup([SET(0, 1), HALT], PINCTRL1=R.pinctrl1(set_base=13, set_count=1))
    owner(c, 13, 2 + 3)                               # engine 3 does not exist (N = 2)
    assert uo_bit(run(c, 4), 2) == [0, 0, 0, 0]


def test_irq_pin_and_miso_bits():
    # uo_out[1] = IRQ pin = |(IRQ_FLAGS & IRQ_EN), registered: set in cycle c -> pad c + 2
    c = setup([IRQ(0, 4), IRQ(0, 1), HALT])
    c.write_reg(R.GLOBAL["IRQ_EN"], 0x02)
    outs = run(c, 5)
    assert uo_bit(outs, 1) == [0, 0, 0, 1, 1]
    assert uo_bit(outs, 0) == [0] * 5


# ---------------------------------------------------------------- host access timing
def test_host_write_visible_next_step_and_rwh():
    c = setup([MOV(2, 0, 1), HALT], start=False)
    c.write_reg(R.eng(0, "X"), 0x1234)                # halted: takes effect
    go(c, 0)
    run(c, 1)
    assert c.engines[0].y == 0x1234
    c = setup([NOP()] * 3 + [MOV(2, 0, 1), HALT])
    c.write_reg(R.eng(0, "X"), 0x5555)                # running: ignored (rwh)
    run(c, 6)
    assert c.engines[0].y == 0
