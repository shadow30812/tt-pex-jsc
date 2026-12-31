"""Scheduled address-zero descriptor read through status OUT, without SPI."""
import pexasm
from bench.usb import SYNC, data_packet


def status_sources(payload):
    if len(payload) not in (4, 8):
        raise ValueError("expected four or eight descriptor bytes")
    packet = bytes([SYNC]) + data_packet("DATA1", payload)
    # E0 continually refills E1 under chain backpressure. No queued word is
    # used for the status reply. The host must reset the pair before reuse.
    feed = ".program feed\n.config autopush=1 push_thresh=16 chain_out=1\n"
    for i in range(0, len(packet), 2):
        feed += f"ldx {packet[i+1]}\nldx {packet[i]}\nin x, 16\n"
    # X is set only after a transmission. Invalid tokens clear the ACK window.
    code = f"""
.program status_cache
.config cdc_ctrl=0x055b cdc_bitp=64 cdc_pins=2 cdc_sync=0x8000 cdc_smask=0xff00
.config in_shift=right out_shift=right
idle: set x, 0
listen: codec hunt
in codec, 8
jmpf flag, idle
mov osr, ><isr
in codec, 16
jmpf flag, handshake
mov y, isr
in codec, 8
jmpf flag, token
jmp idle
token: codec hunt
ldx 0x10
ldx 0
jmpf x!=y, idle
out y, 8
set x, 0
ldx 0x69
jmpf x!=y, idle
set y, {len(packet)//2-1}
wait 0 event se0
send: pull
out codec, 16
jmp y--, send
codec eop
wait 1 event txidle
set x, 1
jmp listen
handshake: jmp !x, idle
out y, 8
set x, 0
ldx 0xd2
jmpf x!=y, idle
status: set x, 0
ldx 0xe1
check: codec hunt
in codec, 8
jmpf flag, status
mov osr, ><isr
out y, 8
jmpf x!=y, status
in codec, 16
jmpf flag, status
mov y, isr
in codec, 8
jmpf flag, end
jmp status
end: shr x, 7
jmp !x, empty
ldx 0x10
ldx 0
jmpf x!=y, status
ldx 0x4b
jmp check
empty: jmpf x!=y, status
ldx 0xd2
ldx 0x80
wait 0 event se0
mov osr, x
out codec, 16
codec eop
wait 1 event txidle
halt
"""
    return feed, code


def status_cache(payload):
    return tuple(pexasm.assemble(s) for s in status_sources(payload))
