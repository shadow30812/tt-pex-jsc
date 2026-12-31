"""Two host-free control writes on EP0, with the new address chosen at build time."""
from bench.usb import data_packet
from host.pex_usb_fixed import address_word


# FS profile: four clocks per bit. Count from TX idle through received EOP.
ACK_COMPLETE_CYCLES = 99


def commit_sources(address):
    if type(address) is not int or not 1 <= address <= 127:
        raise ValueError('expected a nonzero seven-bit USB address')
    token = address_word(address)
    address_crc = data_packet('DATA0', bytes([0, 5, address, 0, 0, 0, 0, 0]))[-2:]
    config_crc = data_packet('DATA0', bytes([0, 9, 1, 0, 0, 0, 0, 0]))[-2:]
    matcher = f""".program control
.config autopush=1 push_thresh=16 chain_out=1 autopull=1 pull_thresh=1 out_shift=right set_base=13 set_count=2 jmp_pin=13
set pins, 0
set y, 0
.wrap_target
idle: out x, 16
jmp !x, transmit
add x, 1
jmpf flag, ack
ldy 195
ldy 46
jmpf x!=y, drop6
out y, 16
jmpf pin, addressed
set x, 5
shl x, 8
jmpf x!=y, drop5
out y, 16
ldx {address}
jmpf x!=y, drop4
ldx {address_crc[1]}
ldx {address_crc[0]}
jmp zeros
addressed: set x, 9
shl x, 8
jmpf x!=y, drop5
out y, 16
set x, 1
jmpf x!=y, drop4
ldx {config_crc[1]}
ldx {config_crc[0]}
zeros: out y, 16
jmpf !y, next
jmp drop3
next: out y, 16
jmpf !y, check
jmp drop2
check: out y, 16
jmpf x!=y, drop1
out y, 1
reject: in y, 16
jmp idle
transmit: jmpf !y, reject
set x, 1
in x, 16
ldx 75
ldx 128
in x, 16
in null, 16
set y, 2
jmp idle
ack: sub y, 2
jmpf flag, commit
set y, 0
jmp idle
commit: jmpf pin, configure
set pins, 1
jmp idle
drop6: out null, 16
drop5: out null, 16
drop4: out null, 16
drop3: out null, 16
drop2: out null, 16
drop1: out null, 16
set y, 0
jmp reject
configure: set pins, 3
.wrap
"""
    line = f""".program ep0_line
.config in_shift=right out_shift=right autopull=1 pull_thresh=8 jmp_pin=13 tmr_prescale=0 tmr_reload0={ACK_COMPLETE_CYCLES}
; Return here after every received packet; only a local TX opens a window.
top: tmr start 0
.wrap_target
hunt: codec hunt
in codec, 8
jmpf flag, top
mov osr, ><isr
in codec, 1
jmpf flag, handshake
in codec, 15
jmpf flag, top
mov y, isr
in codec, 1
jmpf flag, token
jmp top
; The expired bit occupies the upper byte of the PID comparison.
handshake: out y, 8
mov x, status
shr x, 10
ldx 0xd2
jmpf x!=y, top
mov isr, !null
push chain
jmp top
token: codec hunt
jmpf pin, assigned
ldx 16
ldx 0
jmp addr
assigned: ldx {token >> 8}
ldx {token & 255}
addr: jmpf x!=y, top
out y, 8
set x, 0
ldx 0x69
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
jmpf x!=y, top
mov isr, ><x
in codec, 8
push chain
set y, 4
body: mov isr, !null
in codec, 16
push chain
jmp y--, body
mov isr, x
in codec, 1
submit: push chain
out x, 16
jmp !x, top
ldx 210
ldx 128
mov osr, x
out codec, 16
finish: codec eop
wait 1 event txidle
tmr reload0
.wrap
"""
    return matcher, line
