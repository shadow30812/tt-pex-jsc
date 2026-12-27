"""Build a three-byte NMRA DCC baseline packet for dcc.pex."""


def packet(address, instruction):
    if not (1 <= address <= 127 and 0x40 <= instruction <= 0x7f) and (address, instruction) != (255, 0):
        raise ValueError("expected short-address speed/direction or idle")
    # A zero separator precedes each byte. Left-align the end bit.
    return [0xffff, (address << 7) | (instruction >> 2),
            ((instruction & 3) << 14) | ((address ^ instruction) << 5) | 0x10]
