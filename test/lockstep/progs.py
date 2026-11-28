"""Constrained-random PEX programs and engine configurations (isa.md 5, regs.yaml).

Only legal encodings are generated (traps have their own directed test). Blocking
instructions are allowed: the environment toggles pins, the host keeps the FIFOs moving,
and a deadlock is not a failure as long as RTL and model agree on it."""
import random


def ds(rng):
    return rng.randrange(16)


def insn(rng, n, op=None):
    """One legal instruction for a program of length n."""
    if op is None:
        op = rng.choices(range(16), weights=[6, 4, 4, 8, 8, 6, 6, 6, 3, 3, 6, 3, 4, 3, 0, 4])[0]
    d = ds(rng) << 8
    a = rng.randrange(n)
    if op == 0x0:
        return 0x0000 | d | (rng.randrange(4) << 6) | a
    if op == 0x1:
        return 0x1000 | d | (rng.randrange(4) << 6) | a
    if op == 0x2:
        src = rng.randrange(4)
        idx = {0: rng.randrange(24), 1: rng.randrange(24), 2: rng.randrange(8), 3: rng.randrange(3)}[src]
        return 0x2000 | d | (rng.randrange(2) << 7) | (src << 5) | idx
    if op == 0x3:
        src = rng.choice([0, 1, 2, 3, 5, 6, 7])
        return 0x3000 | d | (src << 5) | (int(rng.random() < 0.2) << 4) | rng.randrange(16)
    if op == 0x4:
        dst = rng.choice([0, 1, 2, 3, 5, 6, 7] if rng.random() < 0.1 else [0, 1, 2, 3, 5, 7])
        return 0x4000 | d | (dst << 5) | (int(rng.random() < 0.2) << 4) | rng.randrange(16)
    if op == 0x5:
        pull = rng.randrange(2)
        chain = 0 if pull else int(rng.random() < 0.2)
        return 0x5000 | d | (pull << 7) | (rng.randrange(2) << 6) | (rng.randrange(2) << 5) | (chain << 4)
    if op == 0x6:
        dst = rng.choice([0, 1, 2, 3, 5, 6, 7] + ([4] if rng.random() < 0.1 else []))
        return 0x6000 | d | (dst << 5) | (rng.randrange(4) << 3) | rng.randrange(8)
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
    # SYS: mostly nop / snap / sync, rarely halt or breakpoint
    c = rng.choices([0, 1, 2, 3, 4], weights=[10, 1, 1, 4, 3])[0]
    arg = rng.randrange(16) if c == 4 else 0
    return 0xF000 | d | (c << 5) | arg


def program(rng, n=None):
    n = n or rng.randrange(4, 33)
    return [insn(rng, n) for _ in range(n)]


def engine_cfg(rng, n):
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
    }
