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


def compile_packet(dst, src, ethertype, payload):
    """Compile a 40 MHz one-shot TX pair. Reload before sending another packet."""
    import pexasm
    if len(dst) != 6 or len(src) != 6 or src[0] & 1 or not 0x0600 <= ethertype <= 0xFFFF:
        raise ValueError("expected two six-byte MACs, unicast source and Ethernet II type")
    if len(payload) > 54:
        raise ValueError("payload exceeds the 54-byte one-shot budget")
    body = dst + src + ethertype.to_bytes(2, "big") + payload.ljust(46, b"\0")
    data = body + crc32(body).to_bytes(4, "little")
    words = [int.from_bytes(data[i:i+2], "little") for i in range(0, len(data), 2)]

    # Four words already in E1's FIFO. E0 blocks on each full FIFO, then
    # supplies the next 21 words. The remaining bytes live in E1's program.
    feeder = [".program packet_feed", ".config autopush=1 push_thresh=16 chain_out=1"]
    for word in words[4:25]:
        feeder += [f"ldx {word >> 8}", f"ldx {word & 255}", "in x, 16"]
    feeder.append("halt")
    tx = [".program packet_tx", ".config out_shift=right", "ldx 0x55", "ldx 0x55",
          "set y, 2", "pre: mov osr, x", "out codec, 16", "jmp y--, pre",
          "ldx 0xd5", "ldx 0x55", "mov osr, x", "out codec, 16",
          "set y, 24", "send: pull block", "out codec, 16", "jmp y--, send"]
    for i, word in enumerate(words[25:], 25):
        width = min(16, (len(data)-2*i)*8)
        tx += [f"ldx {word >> 8}", f"ldx {word & 255}", "mov osr, x", f"out codec, {width}"]
    tx += ["codec eop", "wait 1 event txidle", "irq set 0", "halt"]
    programs = [pexasm.assemble("\n".join(lines)+"\n") for lines in (feeder, tx)]
    if max(len(f.words) for f in programs) > 64:
        raise ValueError("instruction budget exceeded")
    return programs, words[:4]
