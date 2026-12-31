"""Preinstalled USB FS EP0 for one exact preaddressed GET_DESCRIPTOR."""
from bench.usb import SYNC, data_packet


def address_word(address):
    """Divide the eleven wire-order bits by x^5 + x^2 + 1 for endpoint zero."""
    message = int(f'{address:011b}'[::-1], 2)
    polynomial = (message << 5) ^ (31 << 11)
    for bit in range(15, 4, -1):
        if polynomial & (1 << bit):
            polynomial ^= 0b100101 << (bit-5)
    check = int(f'{polynomial ^ 31:05b}'[::-1], 2)
    return address | (check << 11)


def fixed_sources(size, address=0):
    if type(address) is not int or not 0 <= address <= 127:
        raise ValueError('USB address must be an integer from 0 to 127')
    lo, hi = address_word(address).to_bytes(2, "little")
    if type(size) is not int or size not in (2, 4, 6, 8):
        raise ValueError('expected 2, 4, 6 or 8 descriptor bytes')
    setup = data_packet('DATA0', bytes.fromhex('800600010000')+bytes([size,0]))[1:]
    descriptor = bytes.fromhex('1201000200000008')[:size]
    packet = bytes([SYNC])+data_packet('DATA1', descriptor)
    # Command 0 = IN, C3 = SETUP data, 4B = status data. FFFF cancels.
    # The final setup marker doubles as the phase and reply (FFFF or 0).
    feed = ['.program matcher', '.config autopush=1 push_thresh=16 chain_out=1 autopull=1 pull_thresh=16',
            'idle: out x, 16', 'jmp !x, send',
            'shr x, 7', 'jmp !x, status', 'sub x, 1', 'jmp x--, bad']
    # SETUP restarts the matcher. Drain exactly the remaining words on mismatch.
    for i in range(0,10,2):
        w = int.from_bytes(setup[i:i+2], 'little')
        feed.append('out y, 16')
        if w < 32:
            feed.append(f'set x, {w}')
        else:
            feed.extend([f'ldx {w>>8}', f'ldx {w&255}'])
        feed.append(f'jmpf x!=y, drop{5-i//2}')
    feed.extend(['out y, 16','jmp accept',
                 'status: out x, 16', 'jmp !x, empty', 'out null, 16', 'jmp reject',
                 'empty: out x, 16', 'jmp !x, reject', 'jmpf !y, reject',
                 'set y, 2', 'accept: in y, 16', 'jmp idle',
                 'send: mov x, !null', 'jmpf x!=y, reject',
                 f'set x, {len(packet)//2-1}', 'in x, 16'])
    for i in range(0,len(packet),2):
        if packet[i:i+2] == bytes(2):
            feed.append('in null, 16')
        else:
            feed.extend([f'ldx {packet[i+1]}', f'ldx {packet[i]}', 'in x, 16'])
    feed.append('jmp idle')
    feed.extend(f'drop{n}: out null, 16' for n in range(5,0,-1))
    feed.extend(['bad: set y, 0','reject: in null, 16'])
    # LDX shifts in a byte. Clear the low address before comparing the PID.
    clear = "set x, 0\n" if lo else ""
    line = f'''.program fixed
.config cdc_ctrl=0x055b cdc_bitp=64 cdc_pins=2 cdc_sync=0x8000 cdc_smask=0xff00
.config in_shift=right out_shift=right autopull=1 pull_thresh=8
top: codec hunt
in codec, 8
jmpf flag, top
mov osr, ><isr
in codec, 16
jmpf flag, top
mov y, isr
in codec, 1
jmpf flag, token
jmp top
token: codec hunt
ldx {hi}
ldx {lo}
jmpf x!=y, top
out y, 8
{clear}ldx 0x69
jmpf x!=y, other
mov isr, null
push chain
out y, 16
jmpf !y, top
send: out codec, 16
jmp y--, send
jmp finish
other: set x, 0
ldx 0x2d
jmpf x!=y, status
set x, 0
ldx 0xc3
jmp receive
poison: mov isr, !null
jmp submit
status: set x, 0
ldx 0xe1
jmpf x!=y, top
set x, 0
ldx 0x4b
receive: in codec, 8
mov osr, ><isr
out y, 8
jmpf x!=y, poison
mov isr, x
push chain
shr x, 7
shl x, 2
mov y, x
body: mov isr, !null
in codec, 16
push chain
jmp y--, body
mov isr, !null
in codec, 1
jmpf flag, submit
mov isr, null
submit: push chain
out x, 16
jmp !x, top
ldx 0xd2
ldx 0x80
mov osr, x
out codec, 16
finish: codec eop
wait 1 event txidle

'''
    return '\n'.join(feed)+'\n',line
