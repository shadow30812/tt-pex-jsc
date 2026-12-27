"""Host framing for pin_stream. Every example idles high on G0."""
from functools import reduce
from operator import xor


def bits(value, width):
    if not 0 <= value < 1 << width:
        raise ValueError("field outside its wire width")
    return [(value >> i) & 1 for i in range(width)]


def crc16(data, polynomial):
    crc = 0xffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (polynomial if crc & 1 else 0)
    return crc.to_bytes(2, "little")


def modbus(unit, register, count):
    if not 1 <= unit <= 247 or not 1 <= count <= 125 or not 0 <= register <= 65536-count:
        raise ValueError("invalid holding-register request")
    body = bytes([unit, 3]) + register.to_bytes(2, "big") + count.to_bytes(2, "big")
    return body + crc16(body, 0xa001)


def ubx_poll(group, message):
    body = bytes([group, message, 0, 0])
    a = b = 0
    for byte in body:
        a = (a + byte) & 255
        b = (b + a) & 255
    return b"\xb5\x62" + body + bytes([a, b])


def dynamixel_ping(device):
    if not 0 <= device <= 253:
        raise ValueError("expected a unicast ID")
    body = bytes([device, 2, 1])
    return b"\xff\xff" + body + bytes([~sum(body) & 255])


def crsf_battery(voltage, current, capacity, percent):
    if not 0 <= percent <= 100:
        raise ValueError("invalid battery percentage")
    body = (b"\x08" + voltage.to_bytes(2, "big") + current.to_bytes(2, "big")
            + capacity.to_bytes(3, "big") + bytes([percent]))
    crc = 0
    for byte in body:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0xd5 if crc & 128 else 0)) & 255
    return bytes([0xc8, len(body)+1]) + body + bytes([crc])


def heartbeat(sequence, system):
    # MAVLink 1 HEARTBEAT, component 1, generic quadrotor in standby.
    body = bytes([9, sequence, system, 1, 0]) + bytes([0, 0, 0, 0, 2, 0, 0, 3, 3])
    return b"\xfe" + body + crc16(body + bytes([50]), 0x8408)


def msp_request(command, payload=b""):
    body = bytes([len(payload), command]) + payload
    return b"$M<" + body + bytes([reduce(xor, body)])


def slip(payload):
    return b"\xc0" + payload.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc") + b"\xc0"


def uart(packet, stops=1):
    return [bit for byte in packet for bit in [0, *bits(byte, 8), *([1]*stops)]]


def manchester(data):
    return [level for bit in data for level in (1-bit, bit)]


def sony(command, address):
    frame = [0]*4 + [1]
    for bit in bits(command, 7) + bits(address, 5):
        frame.extend([0]*(1+bit) + [1])
    return frame


def rc5(toggle, address, command):
    data = [1, 1] + bits(toggle, 1) + bits(address, 5)[::-1] + bits(command, 6)[::-1]
    # Demodulated receiver output. A burst pulls the line low.
    return [level for bit in data for level in (bit, 1-bit)] + [1]


def words(levels):
    if not levels or any(v not in (0, 1) for v in levels):
        raise ValueError("expected binary levels")
    padded = list(levels) + [1]*(-len(levels) % 16)
    return [sum(v << j for j, v in enumerate(padded[i:i+16])) for i in range(0, len(padded), 16)]


# Symbol rate, level sequence. IR outputs are receiver envelopes without a carrier.
STREAMS = {
    "modbus": (19200, uart(modbus(1, 0, 10), 2) + [1]*40),
    "ubx": (115200, uart(ubx_poll(10, 4))),
    "dynamixel": (1000000, uart(dynamixel_ping(1))),
    "crsf": (416666, uart(crsf_battery(168, 15, 1234, 76))),
    "mavlink": (57600, uart(heartbeat(42, 1))),
    "msp": (115200, uart(msp_request(1))),
    "slip": (115200, uart(slip(bytes.fromhex("01 c0 db 02")))),
    "midi": (31250, uart(bytes.fromhex("b0 07 40"))),
    "dali": (2400, manchester([1] + bits(0xfe80, 16)[::-1]) + [1]*4),
    "rc5": (36000/32, rc5(1, 5, 17)),
    "sirc": (1e6/600, sony(21, 1)),
}
