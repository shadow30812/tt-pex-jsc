"""Compile one fixed Ethernet request filter and its reply, loaded before RX."""
from struct import pack
from zlib import crc32
import pexasm
from host.pex_packets import examples, checksum, SRC, DST, IP


def station(name):
    dst, src, kind, payload = examples()[name]
    request = (dst + src + pack('!H', kind) + payload).ljust(60, b'\0')
    if name == 'arp':
        reply = payload[:6] + b'\0\2' + DST + IP[4:] + SRC + IP[:4]
    elif name == 'icmp':
        msg = bytes(4) + payload[24:]
        reply = payload[:12] + IP[4:] + IP[:4] + bytes(2) + pack('!H', checksum(msg)) + msg[4:]
    else:
        raise ValueError(name)
    body = (SRC + DST + pack('!H', kind) + reply).ljust(60, b'\0')
    data = body + pack('<I', crc32(body))
    words = [int.from_bytes(data[i:i+2], 'little') for i in range(0, 64, 2)]
    feed = ['.program feed', '.config autopush=1 push_thresh=16 chain_out=1']
    assert not any(words[23:30])
    for j, w in enumerate(words[4:], 4):
        if j == 23:
            feed += ["set y, 6", "pad: in null, 16", "jmp y--, pad"]
        if 23 <= j < 30:
            continue
        if w:
            feed += [f'ldx {w>>8}', f'ldx {w&255}', 'in x, 16']
        else:
            feed.append('in null, 16')
    feed.append('halt')
    code = ['.program station', '.config in_shift=right out_shift=right', 'codec hunt']
    def skip(n):
        k = len(code)
        code.extend([f'set y, {n-1}', f'w{k}: in codec, 16', f'jmp y--, w{k}'])
    def match(w):
        code.extend([f'ldy {w>>8}', f'ldy {w&255}', 'in codec, 16', 'mov x, isr', 'jmpf x!=y, bad'])
    skip(3)
    match(0xd555)
    skip(6)
    match(int.from_bytes(request[12:14], 'little'))
    offset = 40 if name == 'arp' else 32
    skip((offset-14)//2)
    match(int.from_bytes(request[offset:offset+2], 'little'))
    skip((58-offset)//2)
    match(crc32(request) & 65535)
    match(crc32(request) >> 16)
    code += ['codec rxoff', 'set y, 24', 'gap: jmp y--, gap [15]', 'ldx 0x55', 'ldx 0x55',
             'set y, 2', 'pre: mov osr, x', 'out codec, 16', 'jmp y--, pre',
             'ldx 0xd5', 'ldx 0x55', 'mov osr, x', 'out codec, 16',
             'set y, 31', 'send: pull block', 'out codec, 16', 'jmp y--, send',
             'codec eop', 'wait 1 event txidle', 'irq set 0', 'halt',
             'bad: codec rxoff', 'irq set 1', 'halt']
    return [pexasm.assemble('\n'.join(p)+'\n') for p in (feed, code)], words[:4]
