"""Compile one fixed Ethernet request filter and its reply, loaded before RX."""
from struct import pack
from zlib import crc32
import pexasm
from host.pex_packets import examples, checksum, SRC, DST, IP


def station(name, repeat=False):
    dst, src, kind, payload = examples()[name]
    sender,local=SRC,DST
    if repeat:
        # Sparse local addresses keep the complete reply in the two IMEMs.
        sender,local=bytes.fromhex('020000000000'),bytes.fromhex('020000000100')
        src=sender
        if name=='arp':
            payload=payload[:8]+sender+payload[14:]
        else:
            dst=local
    request = (dst + src + pack('!H', kind) + payload).ljust(60, b'\0')
    if name == 'arp':
        reply = payload[:6] + b'\0\2' + local + IP[4:] + sender + IP[:4]
    elif name == 'icmp':
        msg = bytes(4) + payload[24:]
        reply = payload[:12] + IP[4:] + IP[:4] + bytes(2) + pack('!H', checksum(msg)) + msg[4:]
    else:
        raise ValueError(name)
    body = (sender + local + pack('!H', kind) + reply).ljust(60, b'\0')
    data = body + pack('<I', crc32(body))
    words = [int.from_bytes(data[i:i+2], 'little') for i in range(0, 64, 2)]
    # E1 streams the complete frame through the chain, including the FCS.
    # E0 checks the raw Ethernet residue before it feeds the reply back.
    feed = ['.program feed', '.config autopush=1 push_thresh=16 chain_out=1 out_shift=right',
            'crc init', 'set y, 31', 'rx: pull block', 'out null, 16, crc', 'jmp y--, rx',
            'crc check', 'jmpf flag, valid', 'irq set 1', 'halt', 'valid: irq set 2']
    assert not any(words[23:30])
    count=21 if repeat and name=='arp' else 23
    assert not any(words[count:30])
    previous=None
    for w in words[0 if repeat else 4:count]:
        if repeat and w and w==previous:
            feed.append('in x, 16')
            continue
        if w: previous=w
        if repeat and 0<w<32:
            feed += [f'set x, {w}', 'in x, 16']
            continue
        if w:
            feed += [f'ldx {w>>8}', f'ldx {w&255}', 'in x, 16']
        else:
            feed.append('in null, 16')
    if not repeat: feed.append('halt')
    code = ['.program station', '.config in_shift=right out_shift=right', 'codec hunt',
            'set y, 2', 'pre_rx: in codec, 16', 'jmp y--, pre_rx',
            'ldy 0xd5', 'ldy 0x55', 'in codec, 16', 'mov x, isr', 'jmpf x!=y, bad',
            'set y, 29', 'body: in codec, 16', 'push chain', 'jmp y--, body']
    # Only the target request's FCS is eligible, even for a valid foreign frame.
    for w in (crc32(request) & 65535, crc32(request) >> 16):
        code += [f'ldy {w>>8}', f'ldy {w&255}', 'in codec, 16', 'mov x, isr',
                 'push chain', 'jmpf x!=y, bad']
    code += ['codec rxoff', 'irq take 2', 'set y, 24', 'gap: jmp y--, gap [15]',
             'ldx 0x55', 'ldx 0x55', 'set y, 2', 'pre: mov osr, x', 'out codec, 16',
             'jmp y--, pre', 'ldx 0xd5', 'ldx 0x55', 'mov osr, x', 'out codec, 16',
             f'set y, {count-1}', 'send: pull block', 'out codec, 16', 'jmp y--, send']
    code += [f'set y, {29-count}', 'pad: mov osr, null', 'out codec, 16', 'jmp y--, pad']
    for j in (30,31):
        w = words[j]
        code += [f'ldx {w>>8}', f'ldx {w&255}', 'mov osr, x', 'out codec, 16']
    code += ['codec eop', 'wait 1 event txidle', 'irq set 0', 'halt',
             'bad: codec rxoff', 'irq set 1', 'halt']
    if repeat:
        code[-4]='jmp 0'
    pair = [pexasm.assemble('\n'.join(p)+'\n') for p in (feed, code)]
    pair[0].config.update(CRC_CFG=0xff, CRC_POLY_LO=0x1db7, CRC_POLY_HI=0x04c1,
                          CRC_RESID_LO=0xdd7b, CRC_RESID_HI=0xc704)
    return pair, [] if repeat else words[:4]
