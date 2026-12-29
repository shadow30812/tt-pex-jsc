"""50 MHz demo settings. DShot also needs CLKDIV_FRAC=53. Each tuple gives CLKDIV_INT, owned pin count and TX words.
Use engine 0, consecutive pins from G0. Release G0 before handing over open drain.
"""


def dshot_word(value, telemetry=False):
    if not 0 <= value <= 2047:
        raise ValueError("DShot expects an 11-bit throttle or command")
    data = (value << 1) | int(bool(telemetry))
    return (data << 4) | ((data ^ (data >> 4) ^ (data >> 8)) & 15)


def lin_pid(identifier):
    if not 0 <= identifier < 64:
        raise ValueError("LIN expects a six-bit identifier")
    p0 = (identifier & 0x17).bit_count() & 1
    p1 = 1 ^ ((identifier & 0x3a).bit_count() & 1)
    return identifier | p0 << 6 | p1 << 7


def mdio_write(phy, register, value):
    if not (0 <= phy < 32 and 0 <= register < 32 and 0 <= value < 65536):
        raise ValueError("MDIO expects two five-bit addresses and 16 data bits")
    return (0xffff, 0xffff, 0x5002 | phy << 7 | register << 2, value)


def lin_frame(identifier, first, second):
    if not 0 <= identifier <= 59 or not all(0 <= x < 256 for x in (first, second)):
        raise ValueError("Expected an unconditional frame ID and two bytes")
    pid = lin_pid(identifier)
    total = pid + first + second
    while total > 255:
        total -= 255
    return (0x55 | pid << 8, first | second << 8, 255-total)


OPEN_DRAIN = {"onewire", "cec"}
EXAMPLES_48 = {
    "onewire": (240, 1, (0x44cc,)),
    "swd": (12, 2, (0xe79e, 0xa5)),
    "mdio": (4, 2, mdio_write(3, 5, 0xa55a)),
    "i2s": (8, 3, (0x8123, 0x7ffe, 0x55aa, 0x00ff)),
    "dshot": (5, 1, (dshot_word(1000),)),
    "lin": (625, 1, lin_frame(0x12, 0x34, 0xab)),
    "dmx512": (48, 1, (0, 0x12, 0xe7)),
    "cec": (4800, 1, (0x4480,)),
}


# At 50 MHz, 16 DShot ticks per bit need 5 + 53/256 clocks per tick.
# Other examples use integer divisors. Retain the old 48 MHz replay.
DIVIDERS_50 = dict(onewire=250, swd=13, mdio=4, i2s=8, dshot=5,
                   lin=651, dmx512=50, cec=5000)
EXAMPLES = {name: (DIVIDERS_50[name], pins, words)
            for name, (_, pins, words) in EXAMPLES_48.items()}
FRACTIONS_50 = {"dshot": 53}


def swd_idcode(words):
    """Decode the right-aligned-in-time ACK, two data halves and parity sample."""
    ack, lo, hi, parity = words
    if ack >> 13 != 1:
        raise ValueError("SWD target did not return OK")
    value = lo | (hi << 16)
    if value.bit_count() % 2 != parity >> 15:
        raise ValueError("SWD parity mismatch")
    return value
