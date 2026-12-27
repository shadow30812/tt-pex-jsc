"""Single-controller reads using the PEX i2c_read image."""


def request(address, register, count):
    if not 8 <= address <= 0x77 or (register is not None and not 0 <= register <= 255) or not 1 <= count <= 8:
        raise ValueError("expected a 7-bit target, one pointer byte and 1..8 data bytes")
    prefix = [0] if register is None else [1, (address << 9) | register]
    return prefix + [(address << 9) | 0x100 | ((count - 1) << 1) | (count & 1)]


def unpack(words, count):
    if not 1 <= count <= 8 or len(words) != (count+1)//2:
        raise ValueError("unexpected RX length")
    return b"".join(w.to_bytes(1 if i*2+1 == count else 2, "big")
                    for i, w in enumerate(words))


def pec(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (7 if crc & 128 else 0)) & 255
    return crc


def smbus_word(address, command, reply):
    if len(reply) != 3 or pec(bytes([address*2, command, address*2+1]) + reply):
        raise ValueError("invalid SMBus length or PEC")
    return int.from_bytes(reply[:2], "little")
