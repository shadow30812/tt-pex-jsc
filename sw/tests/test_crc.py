"""CRC unit (isa.md 11, 5.12): presets vs the published "123456789" check values and the
RESID column, fed through an engine one bit per TX word with `out null, 1, crc`."""

import pytest

from helpers import CRC, JMP, MOV, OUT, PULL, SYS, go, run, setup
from pexsim import regs as R

HALT = SYS(1)
DATA = b"123456789"

# preset: (W, check value, LSB-first line order (reflected input), published residue raw R)
CASES = {
    0: (5, 0x19, True, 0x0C),       # CRC-5/USB
    1: (16, 0xB4C8, True, 0x800D),  # CRC-16/USB
    2: (16, 0x29B1, False, 0x0000),  # CRC-16/CCITT-FALSE
    3: (15, 0x059E, False, 0x0000),  # CRC-15/CAN
    4: (8, 0xF4, False, 0x00),      # CRC-8/SMBus
}


def line_bits(value, n, lsb_first):
    order = range(n) if lsb_first else range(n - 1, -1, -1)
    return [(value >> i) & 1 for i in order]


def crc_engine(preset, bits, cfg=None):
    """Engine 0: preset, init, then one CRC bit per TX word. Returns the chip, drained."""
    prog = [CRC(3, preset), CRC(0), PULL(), OUT(3, 1, crc=1), JMP(0, 2),
            CRC(2), MOV(1, 0, 5), HALT]
    c = setup(prog, start=False, SHIFTCTRL=R.shiftctrl(out_right=1))
    for k, v in (cfg or {}).items():
        c.write_reg(R.eng(0, k), v)
    go(c, 0)
    pending = list(bits)
    for _ in range(20 * len(bits) + 100):
        if pending and len(c.engines[0].tx) < 4:
            c.write_reg(R.eng(0, "TXFIFO"), pending.pop(0))
        c.step()
    assert not pending and not c.engines[0].crc.queue
    return c


def finish_with_check(c):
    """Halt at the PULL, jump to the check tail (crc check; mov x, crc; halt)."""
    c.write_reg(R.eng(0, "DBG"), 1)
    c.write_reg(R.eng(0, "PC"), 5)
    c.write_reg(R.eng(0, "DBG"), 0)
    run(c, 5)
    return c.engines[0]


@pytest.mark.parametrize("preset", sorted(CASES))
def test_preset_check_value(preset):
    W, check, lsb, _ = CASES[preset]
    bits = [b for byte in DATA for b in line_bits(byte, 8, lsb)]
    c = crc_engine(preset, bits)
    assert c.read_reg(R.eng(0, "CRC_RESULT")) == check
    e = finish_with_check(c)
    assert e.x == check                            # mov x, crc gives the same result


@pytest.mark.parametrize("preset", sorted(CASES))
def test_preset_residue_and_check_op(preset):
    W, check, lsb, resid = CASES[preset]
    bits = [b for byte in DATA for b in line_bits(byte, 8, lsb)]
    bits += line_bits(check, W, lsb)               # the CRC as transmitted, in line order
    c = crc_engine(preset, bits)
    assert c.engines[0].crc.R == resid
    e = finish_with_check(c)
    assert e.flag == 1                             # crc check: raw R == CRC_RESID


def test_check_fails_on_corrupted_frame():
    W, check, lsb, resid = CASES[2]
    bits = [b for byte in DATA for b in line_bits(byte, 8, lsb)] + line_bits(check ^ 1, W, lsb)
    e = finish_with_check(crc_engine(2, bits))
    assert e.flag == 0


def test_parity_preset():
    bits = [b for byte in DATA for b in line_bits(byte, 8, False)]
    c = crc_engine(5, bits)
    assert c.read_reg(R.eng(0, "CRC_RESULT")) == sum(bits) % 2


def test_custom_config_preset6_keeps_registers():
    # CRC_CFG reset = W 16, POLY 0x1021, INIT 0, XOROUT 0 = CRC-16/XMODEM (check 0x31C3).
    # Preset 6 is "custom: from CRC_CFG / CRC_POLY" -> loading it changes nothing.
    bits = [b for byte in DATA for b in line_bits(byte, 8, False)]
    c = crc_engine(6, bits)
    assert c.read_reg(R.eng(0, "CRC_RESULT")) == 0x31C3
    # CRC-16/KERMIT-like custom: refout + 0x1021, init 0, LSB-first data -> check 0x2189
    bits = [b for byte in DATA for b in line_bits(byte, 8, True)]
    c = crc_engine(7, bits, cfg={"CRC_CFG": 15 | 1 << 5})
    assert c.read_reg(R.eng(0, "CRC_RESULT")) == 0x2189


def test_custom_crc8_maxim_like_width_and_xor():
    # CRC-8 poly 0x31, init all ones, xorout all ones, MSB first, no reflection:
    # computed independently below.
    def ref(data):
        r = 0xFF
        for byte in data:
            r ^= byte
            for _ in range(8):
                r = ((r << 1) ^ 0x31) & 0xFF if r & 0x80 else (r << 1) & 0xFF
        return r ^ 0xFF
    bits = [b for byte in DATA for b in line_bits(byte, 8, False)]
    c = crc_engine(6, bits, cfg={"CRC_CFG": 7 | 1 << 6 | 1 << 7, "CRC_POLY_LO": 0x31})
    assert c.read_reg(R.eng(0, "CRC_RESULT")) == ref(DATA)


def test_width_change_without_init_hides_upper_bits():
    # Lockstep seed 530883849: CCITT (W 16) left R = 0x1021, then the parity preset (W 1)
    # without `crc init`. R keeps its upper bits; result and check see only R[W-1:0], and
    # they come back if the width grows again before a step (isa.md 11; the RTL masks reads).
    from pexsim.crc import CrcUnit
    u = CrcUnit()
    u.preset(2)
    u.R = 0x1021
    u.preset(5)
    assert u.result() == 0x1021 & 1
    assert u.check() is False           # RESID 0, R[0] = 1
    u.R = 0x1020
    assert u.check() is True
    u.preset(2)
    assert u.result() == 0x1020
