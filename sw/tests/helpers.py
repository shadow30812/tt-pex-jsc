"""Test helpers: a hand-written encoder straight from isa.md 5.1 (independent of pexasm),
and chip setup shortcuts."""

import pexsim
from pexsim import regs as R


def W(op, operand=0, ds=0):
    """Instruction word: opcode[15:12], D/S[11:8], operand[7:0] (isa.md 4.2)."""
    return (op & 15) << 12 | (ds & 15) << 8 | (operand & 0xFF)


# One constructor per opcode, fields exactly as in the operand column of table 5.1.
def JMP(cc, addr, ds=0):        return W(0x0, cc << 6 | addr, ds)
def JMPF(cc, addr, ds=0):       return W(0x1, cc << 6 | addr, ds)
def WAIT(pol, src, idx, ds=0):  return W(0x2, pol << 7 | src << 5 | idx, ds)
def IN(src, n, crc=0, ds=0):    return W(0x3, src << 5 | crc << 4 | (n & 15), ds)
def OUT(dst, n, crc=0, ds=0):   return W(0x4, dst << 5 | crc << 4 | (n & 15), ds)
def PUSH(ifc=0, blk=1, chain=0, ds=0): return W(0x5, 0 << 7 | ifc << 6 | blk << 5 | chain << 4, ds)
def PULL(ifc=0, blk=1, ds=0):   return W(0x5, 1 << 7 | ifc << 6 | blk << 5, ds)
def MOV(dst, op, src, ds=0):    return W(0x6, dst << 5 | op << 3 | src, ds)
def SET(dst, data, ds=0):       return W(0x7, dst << 5 | data, ds)
def LDX(imm, ds=0):             return W(0x8, imm, ds)
def LDY(imm, ds=0):             return W(0x9, imm, ds)
def ALU(op, r, arg=0, ds=0):    return W(0xA, op << 5 | r << 4 | arg, ds)
def CRC(op, arg=0, ds=0):       return W(0xB, op << 5 | arg, ds)
def IRQ(mode, idx, rel=0, ds=0): return W(0xC, mode << 6 | rel << 5 | idx, ds)
def TMR(op, imm=0, ds=0):       return W(0xD, op << 6 | imm, ds)
def SYS(op, arg=0, ds=0):       return W(0xF, op << 5 | arg, ds)
def NOP(ds=0):                  return SYS(0, 0, ds)


def setup(prog, e=0, chip=None, start=True, **regs):
    """Load `prog` into engine e, write engine registers given as NAME=value, enable + unhalt."""
    chip = chip or pexsim.Chip(n_engines=2, imem_depth=64, fifo_depth=4)
    assert chip.load(e, prog)
    for name, v in regs.items():
        chip.write_reg(R.eng(e, name), v)
    if start:
        go(chip, e)
    return chip


def go(chip, *engines):
    en = chip.read_reg(R.GLOBAL["CTRL"]) & 0xF
    for e in engines:
        en |= 1 << e
    chip.write_reg(R.GLOBAL["CTRL"], en)
    for e in engines:
        d = chip.read_reg(R.eng(e, "DBG"))
        chip.write_reg(R.eng(e, "DBG"), d & ~1)


def owner(chip, pin, code):
    k, i = divmod(pin, 5)
    a = R.GLOBAL[f"PIN_OWNER{k}"]
    v = chip.read_reg(a) & ~(7 << 3 * i)
    chip.write_reg(a, v | code << 3 * i)


def retires(chip, e=0):
    return [r for r in chip.retired if r["engine"] == e]


def retire_cycles(chip, e=0):
    return [r["cycle"] for r in retires(chip, e)]


def run(chip, n, ui_in=0, uio_in=0):
    return [chip.step(ui_in, uio_in) for _ in range(n)]


def uo_bit(outs, bit):
    return [(o["uo_out"] >> bit) & 1 for o in outs]


FIRMWARE = __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "firmware")


def firmware(name):
    import pexasm
    with open(f"{FIRMWARE}/{name}.pex") as f:
        return pexasm.assemble(f.read())


def install(chip, e, prog, start=True, **regs):
    """Load a pexasm Program into engine e: words + its config dict + extra NAME=value regs."""
    assert chip.load(e, prog.words)
    for name, v in {**prog.config, **regs}.items():
        chip.write_reg(R.eng(e, name), v)
    if start:
        go(chip, e)
    return chip
