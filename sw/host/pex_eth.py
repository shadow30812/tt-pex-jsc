"""Prepare the four TX FIFO words for either 40 MHz Ethernet demo."""
from zlib import crc32


def frame_words(suffix=1, ethertype=0x88B5):
    """Broadcast from 02:00:00:00:xx:xx with a 46-byte countdown payload."""
    if not 0 <= suffix <= 0xFFFF or not 0x0600 <= ethertype <= 0xFFFF:
        raise ValueError("expected a 16-bit suffix and EtherType in 0x0600..0xffff")
    fields = suffix.to_bytes(2, "big") + ethertype.to_bytes(2, "big")
    header = b"\xff" * 6 + b"\x02\x00\x00\x00" + fields
    payload = b"".join(i.to_bytes(2, "little") for i in range(22, -1, -1))
    fifo = fields + crc32(header + payload).to_bytes(4, "little")
    return [int.from_bytes(fifo[i:i+2], "little") for i in range(0, 8, 2)]
