"""Register address map, transcribed by hand from docs/regs.yaml (v1).

Addresses are 8-bit word addresses. Engine e's block starts at ENGINE_BASE + e * ENGINE_STRIDE.
"""

ID_VALUE = 0x5045
VERSION_VALUE = 0x0001

GLOBAL = {
    "ID": 0x00, "VERSION": 0x01, "CTRL": 0x02, "STATUS": 0x03,
    "IRQ_EN": 0x04, "IRQ_FLAGS": 0x05, "TSTAMP": 0x06,
    "GPIO_OUT_LO": 0x08, "GPIO_OUT_HI": 0x09, "GPIO_OE_LO": 0x0A, "GPIO_OE_HI": 0x0B,
    "GPIO_IN_LO": 0x0C, "GPIO_IN_HI": 0x0D,
    "PIN_OWNER0": 0x10, "PIN_OWNER1": 0x11, "PIN_OWNER2": 0x12, "PIN_OWNER3": 0x13,
    "PIN_OWNER4": 0x14,
    "PIN_OD": 0x18, "PIN_INV_LO": 0x19, "PIN_INV_HI": 0x1A,
    "PIN_FILT0": 0x1B, "PIN_FILT1": 0x1C, "PIN_FILT2": 0x1D,
}

ENGINE_BASE = 0x40
ENGINE_STRIDE = 0x20

ENGINE = {
    "CLKDIV_INT": 0x00, "CLKDIV_FRAC": 0x01, "WRAP": 0x02, "EXECCTRL": 0x03,
    "SHIFTCTRL": 0x04, "PINCTRL0": 0x05, "PINCTRL1": 0x06,
    "PC": 0x07, "X": 0x08, "Y": 0x09, "ISR": 0x0A, "OSR": 0x0B, "DBG": 0x0C,
    "TMR_RELOAD0": 0x0D, "TMR_RELOAD1": 0x0E, "TMR_PRESCALE": 0x0F,
    "TXFIFO": 0x10, "RXFIFO": 0x11, "FIFO_STAT": 0x12,
    "CDC_CTRL": 0x13, "CDC_BITP": 0x14, "CDC_PINS": 0x15, "CDC_SYNC": 0x16,
    "CDC_SMASK": 0x17, "CDC_STAT": 0x18,
    "CRC_CFG": 0x1A, "CRC_POLY_LO": 0x1B, "CRC_POLY_HI": 0x1C,
    "CRC_RESID_LO": 0x1D, "CRC_RESID_HI": 0x1E, "CRC_RESULT": 0x1F,
}
ENGINE_BY_OFFSET = {v: k for k, v in ENGINE.items()}
GLOBAL_BY_ADDR = {v: k for k, v in GLOBAL.items()}

# Writable-bit masks for plain rw registers (unlisted bits read 0).
SHIFTCTRL_MASK = 0x4FFF          # push/pull_thresh, autopush/pull, in/out_right, chain_out
EXECCTRL_MASK = 0x03FF
PINCTRL0_MASK = 0x7FFF
PINCTRL1_MASK = 0x1FFF
WRAP_MASK = 0x0FFF
CRC_CFG_MASK = 0x00FF


def eng(e, name):
    """Address of engine e's register `name`."""
    return ENGINE_BASE + e * ENGINE_STRIDE + ENGINE[name]


def addr(name, e=None):
    """Address of a global register (e=None) or an engine register."""
    return GLOBAL[name] if e is None else eng(e, name)


# Field helpers for building register values in tests and tools.
def shiftctrl(push_thresh=0, pull_thresh=0, autopush=0, autopull=0, in_right=0,
              out_right=0, chain_out=0):
    return ((push_thresh & 15) | (pull_thresh & 15) << 4 | autopush << 8 | autopull << 9
            | in_right << 10 | out_right << 11 | chain_out << 14)


def execctrl(ss_count=0, ss_opt=0, ss_pindirs=0, jmp_pin=0):
    return (ss_count & 7) | ss_opt << 3 | ss_pindirs << 4 | (jmp_pin & 31) << 5


def pinctrl0(in_base=0, out_base=0, out_count=0):
    return (in_base & 31) | (out_base & 31) << 5 | (out_count & 31) << 10


def pinctrl1(set_base=0, set_count=0, ss_base=0):
    return (set_base & 31) | (set_count & 7) << 5 | (ss_base & 31) << 8


def wrap(top=63, bottom=0):
    return (top & 63) | (bottom & 63) << 6


def dbg(halt=0, step=0, bp_en=0, bp_addr=0):
    return halt | step << 1 | bp_en << 2 | (bp_addr & 63) << 3
