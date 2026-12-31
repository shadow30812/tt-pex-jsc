"""Construct independent wire bytes, low nibble first, with Ethernet FCS."""
from zlib import crc32
from pathlib import Path


def frame(payload):
    return b'\x55'*7+b'\xd5'+payload+crc32(payload).to_bytes(4,'little')


if __name__=='__main__':
    dst=bytes.fromhex('020001000000')
    src=bytes.fromhex('02456789abcd')
    request=frame(dst+src+bytes.fromhex('88b5beef')+bytes(range(44)))
    reply=frame(src+dst+bytes.fromhex('88b6beef')+bytes(44))
    for name,data in [('req',request),('resp',reply)]:
        Path(name+'.hex').write_text(''.join(f'{v&15:x}\n{v>>4:x}\n' for v in data))
