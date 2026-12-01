"""JTAG controller firmware (sw/firmware/jtag.pex) with the host library sw/host/pex_jtag.py,
on pexsim, against the TAP model in jtag_ref.py (written from IEEE 1149.1, not from the
firmware)."""

import os
import random
import sys

import pytest

from helpers import firmware, install, owner
from jtag_ref import BYPASS, IDCODE, IR_LEN, NAMES, RTI, USER, USER_LEN, Chain
from pexsim import Chip
from pexsim import regs as R

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "host"))
from pex_jtag import Jtag  # noqa: E402

TMS, TDI, TCK = 13, 14, 15       # G13..G15 = uo_out[2..4]
TDO_IN = 3                       # G8 = ui_in[3]


def run(j, chain, clkdiv=1, max_cycles=200_000):
    """Run the queued operations through engine 0 against `chain`; return the RX words."""
    c = Chip()
    install(c, 0, firmware("jtag"), CLKDIV_INT=clkdiv)
    for p in (TMS, TDI, TCK):
        owner(c, p, 2)
    tx, rx = j.words(), []
    for _ in range(max_cycles):
        if tx and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), tx.pop(0))
        o = c.step(chain.tdo << TDO_IN, 0)["uo_out"]
        chain.step((o >> 4) & 1, (o >> 2) & 1, (o >> 3) & 1)
        while c.engines[0].rx.q:
            rx.append(c.read_reg(R.eng(0, "RXFIFO")))
        if not tx and len(rx) == len(j.words()):
            break
    assert len(rx) == len(j.words()), "engine stalled"
    for _ in range(14 * clkdiv):              # the last TCK's rising edge comes after its TDO
        o = c.step(chain.tdo << TDO_IN, 0)["uo_out"]
        chain.step((o >> 4) & 1, (o >> 2) & 1, (o >> 3) & 1)
    return rx, chain


def test_reference_tap():
    """The TAP model on its own: the reset sequence reaches Run-Test/Idle and IDCODE shifts
    out LSB first."""
    ch = Chain(0x149511C3)
    for tms in (1, 1, 1, 1, 1, 0, 1, 0, 0):          # reset, idle, Select-DR, Capture-DR, Shift-DR
        ch.step(1, tms, 0)
        ch.step(0, tms, 0)
    assert NAMES[ch.taps[0].state] == "Shift-DR"
    bits = []
    for i in range(32):
        bits.append(ch.tdo)
        ch.step(1, int(i == 31), 0)
        ch.step(0, int(i == 31), 0)
    assert sum(b << i for i, b in enumerate(bits)) == 0x149511C3


def test_idcode_after_reset():
    j = Jtag()
    j.reset()
    j.shift_dr(0, 32)
    rx, ch = run(j, Chain(0x149511C3))
    assert j.results(rx) == [0x149511C3]
    assert ch.taps[0].state == RTI and ch.edges == len(j.words()) * 8


def test_tck_waveform():
    """TCK is 7 cycles low, 7 high at CLKDIV 1; TMS and TDI change only while TCK is low."""
    j = Jtag()
    j.reset()
    j.shift_dr(0x5A5A, 16)
    c = Chip()
    install(c, 0, firmware("jtag"), CLKDIV_INT=1)
    for p in (TMS, TDI, TCK):
        owner(c, p, 2)
    for w in j.words()[:4]:
        c.write_reg(R.eng(0, "TXFIFO"), w)
    pads = []
    for _ in range(8 * 14 * 4):
        o = c.step(0, 0)["uo_out"]
        pads.append(((o >> 4) & 1, (o >> 2) & 1, (o >> 3) & 1))
        while c.engines[0].rx.q:
            c.read_reg(R.eng(0, "RXFIFO"))
    tck = [p[0] for p in pads]
    rises = [t for t in range(1, len(tck)) if tck[t] and not tck[t - 1]]
    assert {b - a for a, b in zip(rises, rises[1:])} == {14}
    lows = [t for t in range(1, len(tck)) if not tck[t] and tck[t - 1]]
    assert all(r - f == 7 for f, r in zip(lows, rises[1:]))
    for t in range(1, len(pads)):
        if pads[t][1:] != pads[t - 1][1:]:
            assert pads[t][0] == 0, f"TMS/TDI changed with TCK high at cycle {t}"


def test_chain_of_three():
    """Three TAPs: read all IDCODEs in one 96-bit scan (TAP 0 is nearest TDI, so its IDCODE
    comes out last), then read the IR capture pattern of all three in one 12-bit IR scan."""
    ids = [0x149511C3, 0x0BA00477, 0x2F0C9E85]
    j = Jtag()
    j.reset()
    j.shift_dr(0, 96)
    j.shift_ir(0xFFF, 3 * IR_LEN)                     # all BYPASS
    rx, ch = run(j, Chain(*ids))
    dr, ir = j.results(rx)
    assert dr == ids[2] | ids[1] << 32 | ids[0] << 64
    assert ir == 0b0001_0001_0001
    assert [t.ir for t in ch.taps] == [BYPASS] * 3


def test_bypass_and_user_register():
    """Write the middle TAP's USER register with the other two in BYPASS (1 bit each), read it
    back, and check the bypass bits are 0, as 1149.1 requires."""
    ids = [0x149511C3, 0x0BA00477, 0x2F0C9E85]
    ir = BYPASS | USER << IR_LEN | BYPASS << 2 * IR_LEN          # TAP 2's IR is shifted in first
    j = Jtag()
    j.reset()
    j.shift_ir(ir, 3 * IR_LEN)
    j.shift_dr(0xBEEF << 1, USER_LEN + 2)                        # bypass bit, USER, bypass bit
    j.shift_dr(0x1234 << 1, USER_LEN + 2)                        # reads 0xBEEF back
    rx, ch = run(j, Chain(*ids))
    _, _, back = j.results(rx)
    assert [t.ir for t in ch.taps] == [BYPASS, USER, BYPASS]
    assert ch.taps[1].user == 0x1234
    assert back & 1 == 0 and back >> (USER_LEN + 1) == 0         # the two bypass registers
    assert (back >> 1) & 0xFFFF == 0xBEEF


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_user_writes(seed):
    """Random values through the USER register, each read back by the next scan."""
    rnd = random.Random(seed)
    vals = [rnd.randrange(1 << USER_LEN) for _ in range(6)]
    j = Jtag()
    j.reset()
    j.shift_ir(USER, IR_LEN)
    for v in vals + [0]:
        j.shift_dr(v, USER_LEN)
    j.idle(rnd.randrange(8))
    rx, _ = run(j, Chain(0x149511C3))
    assert j.results(rx)[2:] == vals                             # [0] is IR, [1] the reset value


@pytest.mark.parametrize("clkdiv", [1, 3, 10])
def test_clock_divider(clkdiv):
    """The same scan at three TCK rates (fclk/14, /42, /140)."""
    j = Jtag()
    j.reset()
    j.shift_dr(0, 32)
    j.shift_ir(IDCODE, IR_LEN)
    j.shift_dr(0, 32)
    rx, _ = run(j, Chain(0x0BA00477), clkdiv=clkdiv, max_cycles=400_000)
    assert j.results(rx) == [0x0BA00477, 0b0001, 0x0BA00477]
