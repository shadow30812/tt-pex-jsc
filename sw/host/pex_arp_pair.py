"""Two ARP requester MACs on one 40 MHz Manchester image."""
from struct import pack, unpack
from zlib import crc32
import pexasm
IP = bytes.fromhex("0a0000010a000002")


def frames(mac):
    peer = bytes([mac]) + bytes(5)
    local = bytes.fromhex("020002000200")
    header = bytes.fromhex("0806000108000604")
    req = b"\xff"*6 + peer + header + b"\0\1" + peer + IP[:4] + bytes(6) + IP[4:]
    rep = peer + local + header + b"\0\2" + local + IP[4:] + peer + IP[:4]
    data = rep.ljust(60, b"\0")
    return crc32(req.ljust(60, b"\0")), unpack("<32H", data + pack("<I", crc32(data)))


def arp_pair():
    (a, first), (b, second) = map(frames, (2, 6))
    # The extra chain word identifies the matching FCS, or zero. Always
    # consume all 32 frame words first, even on rejection, to stay aligned.
    feed = [".program feed", ".config autopush=1 push_thresh=16 chain_out=1 out_shift=right",
            "start: crc init", "set y, 31", "rx: pull", "out null, 16, crc",
            "jmp y--, rx", "pull", "mov y, osr", "crc check", "jmpf flag, ok",
            "set y, 0", "ok: in y, 16", "jmpf !y, start"]
    low = None
    for i, w in enumerate(first[1:21], 1):
        if w != second[i]:
            assert (w, second[i]) == (2, 6)
            feed.append("in y, 16")
        elif not w:
            feed.append("in null, 16")
        elif i in (4, 5, 12, 13):
            assert first[i-1] == w == 2
            feed.append("in x, 16")
        elif low == w >> 8:
            feed.extend([f"ldx {w&255}", "in x, 16"])
            low = w & 255
        elif w < 32:
            low = w
            feed.extend([f"set x, {w}", "in x, 16"])
        else:
            low = w & 255
            feed.extend([f"ldx {w>>8}", f"ldx {w&255}", "in x, 16"])
    feed += ["set x, 2", "jmpf x!=y, other"]
    for label, words in (("", first), ("other: ", second)):
        for w in words[30:]:
            feed += [label + f"ldx {w>>8}", f"ldx {w&255}", "in x, 16"]
            label = ""
        if words == first:
            feed += ["jmp start"]
    code = f"""
.program wire
.config in_shift=right out_shift=right autopull=1 pull_thresh=16
start: codec hunt
set y, 3
pre: in codec, 16
jmp y--, pre
mov x, isr
ldy 0xd5
ldy 0x55
jmpf x!=y, start
set y, 30
body: in codec, 16
mov x, isr
push chain
jmp y--, body
in codec, 16
mov osr, isr
push chain
codec rxoff
ldy {a>>8&255}
ldy {a&255}
jmpf x!=y, other
ldy {a>>24}
ldy {a>>16&255}
set x, 2
jmp high
other: ldy {b>>8&255}
ldy {b&255}
jmpf x!=y, bad
ldy {b>>24}
ldy {b>>16&255}
set x, 6
high: mov isr, x
mov x, osr
jmpf x!=y, bad
jmp verdict
bad: mov isr, null
verdict: push chain
pull
mov x, osr
jmp !x, start
mov isr, x
set y, 24
gap: jmp y--, gap [15]
ldx 0x55
ldx 0x55
set y, 2
preamble: mov osr, x
out codec, 16
jmp y--, preamble
ldx 0xd5
mov osr, ><x
out codec, 16
mov osr, isr
out codec, 16
set y, 19
send: out codec, 16
jmp y--, send
set y, 8
pad: mov osr, null
out codec, 16
jmp y--, pad
out codec, 16
out codec, 16
codec eop
wait 1 event txidle
"""
    pair = pexasm.assemble("\n".join(feed)+"\n"), pexasm.assemble(code)
    pair[0].config.update(CRC_CFG=0xff, CRC_POLY_LO=0x1db7, CRC_POLY_HI=0x04c1,
                          CRC_RESID_LO=0xdd7b, CRC_RESID_HI=0xc704)
    return pair
