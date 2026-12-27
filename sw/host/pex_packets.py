"""Small offline fixtures for the bounded Ethernet transmitter. No sockets."""
from ipaddress import ip_address
from struct import pack

SRC = bytes.fromhex("02112233abcd")
DST = bytes.fromhex("020304050607")
IP = ip_address("192.0.2.1").packed + ip_address("192.0.2.2").packed
IP6 = ip_address("2001:db8::1").packed + ip_address("2001:db8::2").packed


def checksum(data):
    data += bytes(len(data) % 2)
    total = sum(int.from_bytes(data[i:i+2], "big") for i in range(0, len(data), 2))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (~total) & 65535


def ipv4(protocol, data):
    header = pack("!BBHHHBBH", 0x45, 0, 20+len(data), 42, 0, 64, protocol, 0) + IP
    return DST, SRC, 0x0800, header[:10] + pack("!H", checksum(header)) + IP + data


def udp(port, payload):
    length = 8 + len(payload)
    header = pack("!HHHH", 53001, port, length, 0)
    value = checksum(IP + pack("!HH", 17, length) + header + payload) or 65535
    return ipv4(17, header[:6] + pack("!H", value) + payload)


def examples():
    arp = bytes.fromhex("0001080006040001") + SRC + IP[:4] + bytes(6) + IP[4:]
    echo = bytes.fromhex("0800000012340001") + b"PEX"
    ping = echo[:2] + pack("!H", checksum(echo)) + echo[4:]
    echo6 = bytes.fromhex("8000000012340001") + b"PEX"
    pseudo = IP6 + pack("!II", len(echo6), 58)
    echo6 = echo6[:2] + pack("!H", checksum(pseudo+echo6)) + echo6[4:]
    ipv6 = pack("!IHBB", 6 << 28, len(echo6), 58, 64) + IP6 + echo6
    dns = bytes.fromhex("123401000001000000000000") + b"\x03pex\x04test\0\0\x01\0\x01"
    lldp = b"\x02\x07\x04"+SRC+b"\x04\x03\x05P0\x06\x02\0\x78\0\0"
    # One-step PTPv2 Sync, sequence 7. Timestamp is a fixture, not a clock reading.
    ptp = (bytes.fromhex("0002002c") + bytes(16) + bytes.fromhex("021122fffe33abcd000100070000")
           + bytes.fromhex("00000000002a00000000"))
    return {
        "pause": (bytes.fromhex("0180c2000001"), SRC, 0x8808, bytes.fromhex("00010020")),
        "eapol": (bytes.fromhex("0180c2000003"), SRC, 0x888E, bytes.fromhex("02010000")),
        "ptp": (bytes.fromhex("011b19000000"), SRC, 0x88F7, ptp),
        "arp": (b"\xff"*6, SRC, 0x0806, arp),
        "vlan": (b"\xff"*6, SRC, 0x8100, pack("!HH", 37, 0x0806) + arp),
        "lldp": (bytes.fromhex("0180c200000e"), SRC, 0x88CC, lldp),
        "icmp": ipv4(1, ping),
        "icmp6": (DST, SRC, 0x86DD, ipv6),
        "dns": udp(53, dns),
        "tftp": udp(69, b"\0\x01demo.bin\0octet\0"),
        "syslog": udp(514, b"<14>Dec 27 12:00:00 p ok"),
        "rip": udp(520, bytes.fromhex("01020000") + bytes(16) + bytes.fromhex("00000010")),
        "coap": udp(5683, bytes.fromhex("40011234b3") + b"pex"),
    }
