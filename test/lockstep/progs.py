"""Constrained-random PEX programs and engine configurations (isa.md 5, regs.yaml).

Only legal encodings are generated (traps have their own directed test). Blocking
instructions are allowed: the environment toggles pins, the host keeps the FIFOs moving,
and a deadlock is not a failure as long as RTL and model agree on it."""
import os
import random

# PEX_CODEC=1: the line codec is built into every engine (isa.md 13); programs use it and
# engines configure it. PEX_CODEC1=1: codec in engine 1 only, and engine 1 has no CRC unit
# (the PEX_CODEC1 RTL build). Programs only use what their engine has.
CODEC1 = os.environ.get("PEX_CODEC1") == "1"
CODEC = os.environ.get("PEX_CODEC") == "1" or CODEC1
HAS_CODEC = [CODEC and (not CODEC1 or e == 1) for e in range(4)]
HAS_CRC = [not (CODEC1 and e == 1) for e in range(4)]


def ds(rng):
    return rng.randrange(16)


def insn(rng, n, op=None, codec=CODEC, crc=True):
    """One legal instruction for a program of length n, for an engine with or without the
    codec and the CRC unit. With both defaults the random sequence is the one older seeds used."""
    if op is None:
        op = rng.choices(range(16), weights=[6, 4, 4, 8, 8, 6, 6, 6, 3, 3, 6, 3 if crc else 0, 4, 3,
                                             5 if codec else 0, 4])[0]
    d = ds(rng) << 8
    a = rng.randrange(n)
    if op == 0x0:
        return 0x0000 | d | (rng.randrange(4) << 6) | a
    if op == 0x1:
        return 0x1000 | d | (rng.randrange(4) << 6) | a
    if op == 0x2:
        src = rng.randrange(4)
        idx = {0: rng.randrange(24), 1: rng.randrange(24), 2: rng.randrange(8),
               3: rng.randrange(9 if codec else 3)}[src]
        return 0x2000 | d | (rng.randrange(2) << 7) | (src << 5) | idx
    if op == 0x3:
        src = rng.choice([0, 1, 2, 3, 5, 6, 7] + [4, 4, 4] * codec)
        return 0x3000 | d | (src << 5) | (int(rng.random() < 0.2 and crc) << 4) | rng.randrange(16)
    if op == 0x4:
        dst = rng.choice(([0, 1, 2, 3, 5, 6, 7] if rng.random() < 0.1 else [0, 1, 2, 3, 5, 7])
                         + [4, 4, 4] * codec)
        return 0x4000 | d | (dst << 5) | (int(rng.random() < 0.2 and crc) << 4) | rng.randrange(16)
    if op == 0x5:
        pull = rng.randrange(2)
        chain = 0 if pull else int(rng.random() < 0.2)
        return 0x5000 | d | (pull << 7) | (rng.randrange(2) << 6) | (rng.randrange(2) << 5) | (chain << 4)
    if op == 0x6:
        dst = rng.choice([0, 1, 2, 3, 5, 6, 7] + ([4] if rng.random() < 0.1 else []))
        mop, src = rng.randrange(4), rng.randrange(8)
        if src == 5 and not crc:                    # CRC result: status instead
            src = 4
        return 0x6000 | d | (dst << 5) | (mop << 3) | src
    if op == 0x7:
        return 0x7000 | d | (rng.randrange(5) << 5) | rng.randrange(32)
    if op in (0x8, 0x9):
        return (op << 12) | d | rng.randrange(256)
    if op == 0xA:
        alu = rng.randrange(8)
        arg = 0 if 2 <= alu <= 5 else rng.randrange(16)
        return 0xA000 | d | (alu << 5) | (rng.randrange(2) << 4) | arg
    if op == 0xB:
        c = rng.choice([0, 1, 1, 2, 3])
        arg = rng.randrange(1, 17) if c == 1 else (rng.randrange(8) if c == 3 else 0)
        return 0xB000 | d | (c << 5) | arg
    if op == 0xC:
        return 0xC000 | d | (rng.randrange(4) << 6) | (rng.randrange(2) << 5) | rng.randrange(8)
    if op == 0xD:
        return 0xD000 | d | (rng.randrange(4) << 6) | rng.randrange(64)
    if op == 0xE:                                   # CODEC: hunt, rxoff, eop, line
        c = rng.choices([0, 1, 2, 3], weights=[3, 1, 3, 2])[0]
        return 0xE000 | d | (c << 5) | (rng.randrange(4) if c == 3 else 0)
    # SYS: mostly nop / snap / sync, rarely halt or breakpoint
    c = rng.choices([0, 1, 2, 3, 4], weights=[10, 1, 1, 4, 3])[0]
    arg = rng.randrange(16) if c == 4 else 0
    return 0xF000 | d | (c << 5) | arg


def program(rng, n=None, e=0):
    n = n or rng.randrange(4, 33)
    return [insn(rng, n, codec=HAS_CODEC[e], crc=HAS_CRC[e]) for _ in range(n)]


def engine_cfg(rng, n, e=0):
    top = rng.randrange(n)
    bottom = rng.randrange(top + 1)
    ssc = rng.randrange(5)
    return {
        "CLKDIV_INT": rng.choice([1, 1, 1, 2, 3]),
        "CLKDIV_FRAC": rng.choice([0, 0, 0, 64, 200]),
        "WRAP": (bottom << 6) | top,
        "EXECCTRL": (rng.randrange(24) << 5) | (rng.randrange(2) << 4) | (rng.randrange(2) << 3) | ssc,
        "SHIFTCTRL": (int(rng.random() < 0.2) << 14) | (rng.randrange(2) << 11) | (rng.randrange(2) << 10)
                     | (rng.randrange(2) << 9) | (rng.randrange(2) << 8) | (rng.randrange(16) << 4) | rng.randrange(16),
        "PINCTRL0": (rng.randrange(17) << 10) | (rng.randrange(24) << 5) | rng.randrange(24),
        "PINCTRL1": (rng.randrange(24) << 8) | (rng.randrange(6) << 5) | rng.randrange(24),
        "TMR_RELOAD0": rng.randrange(1, 40),
        "TMR_RELOAD1": rng.randrange(0, 200),
        "TMR_PRESCALE": rng.choice([0, 0, 1, 3]),
        **(codec_cfg(rng) if HAS_CODEC[e] else {}),
    }


def codec_cfg(rng):
    """Random codec setup (regs.yaml CDC_*): short bit periods so frames finish quickly."""
    sync = rng.randrange(1 << 16)
    return {
        "CDC_CTRL": rng.randrange(1 << 12) | int(rng.random() < 0.9),
        "CDC_BITP": rng.choice([16, 24, 32, 40, 48, 64, rng.randrange(16, 160)]),
        "CDC_PINS": rng.randrange(1 << 10),
        "CDC_SYNC": sync,
        "CDC_SMASK": rng.choice([0, 0x8000, 0xC000, 0xFF00, rng.randrange(1 << 16)]),
    }


def codec_pair(rng):
    """A codec link over a virtual pin (isa.md 10: pins 19-23 read back their own output):
    engine 0 transmits frames from its TX FIFO, engine 1 hunts, receives and pushes. Same
    line setup on both sides, a few percent of bit-period mismatch. Returns
    (programs, configs, tx pin, pin count)."""
    p = rng.randrange(19, 23)
    ctrl = rng.randrange(1 << 12) | 1
    diff = (ctrl >> 3) & 1
    bitp = rng.randrange(24, 400)                         # 1.5 to 25 cycles per bit
    smask = rng.choice([0, 0, 0x8000, 0xC000])
    sync = rng.randrange(1 << 16)
    reps = rng.randrange(4)
    tx = [0x4080 | rng.randrange(16),                     # 0: out codec, n
          0x0080 | 0,                                     # 1: jmp x-- 0
          0xE040,                                         # 2: codec eop
          0x20E3,                                         # 3: wait 1 txidle
          0x7020 | reps,                                  # 4: set x, reps
          0x0000]                                         # 5: jmp 0
    rx = [0xE000,                                         # 0: codec hunt
          0x3080 | rng.randrange(16),                     # 1: in codec, n
          0x10C0,                                         # 2: jmpf flag 0 (frame over)
          0x0001]                                         # 3: jmp 1
    cfgs = []
    for e, img in enumerate((tx, rx)):
        c = engine_cfg(rng, len(img), e)
        c["CLKDIV_INT"], c["CLKDIV_FRAC"] = 1, 0
        c["WRAP"] = len(img) - 1
        c["EXECCTRL"] &= ~7                               # no side-set
        c["SHIFTCTRL"] = (c["SHIFTCTRL"] & ~(3 << 8) & ~(1 << 14)) | (1 << 9 if e == 0 else 1 << 8)
        c["CDC_CTRL"] = ctrl if e == 0 else ctrl & ~(1 << 9)     # receiver never idles driven
        c["CDC_BITP"] = bitp if e == 0 else max(16, bitp + rng.randrange(-bitp // 32, bitp // 32 + 1))
        c["CDC_PINS"] = (p << 5) | p
        c["CDC_SYNC"], c["CDC_SMASK"] = sync, smask
        cfgs.append(c)
    return [tx, rx], cfgs, p, 1 + diff
