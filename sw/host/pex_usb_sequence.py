"""Scheduled USB control script for address 30. The CRC selectors are
specific to these requests and do not uniquely identify arbitrary SETUPs.
Use the exact-match responders for general negative tests.
"""
import pexasm
from host.pex_usb_commit import ACK_COMPLETE_CYCLES

MATCH = """.program seq_match
.side_set 2 opt
.config ss_base=13 autopush=1 push_thresh=16 chain_out=1 autopull=1 pull_thresh=1 out_shift=right set_base=13 set_count=2 jmp_pin=13
.wrap_target
; Each message starts with 0 (IN), ffff (ACK), or token PID + data PID.
; Combine the SETUP tag and all five words in the USB residue check.
idle: crc init
out isr,16,crc
mov x,isr
jmp !x,send
add x,1
jmpf flag,ack
set y,4
and y,x
loop: out x,16,crc
jmp y--,loop
; OUT status has a zero CRC and must also have the exact header below.
jmp !x,status
; Match the received CRC for a two-byte GET, SET_ADDRESS 30 or CONFIG 1.
jmpf pin,config
ldy 52
ldy 237
jmpf x!=y,address
set y,2
jmp confirm
address: ldy 74
ldy 233
jmp check
config: ldy 37
ldy 39
check: jmpf x!=y,drop
set y,1
confirm: crc check
jmpf flag,mark
drop: out null,16
cancel: set y,0
reject: in null,16
jmp idle
status: mov x,isr
ldy 75
ldy 225
jmpf x!=y,drop
set y,0
; The marker loses bit 0 if the codec consumed a bit instead of EOP.
mark: out x,1
jmp !x,cancel
ldx 210
ldx 128
in x,16
jmp idle
; E1 reads only the low two bits of Y. 5 resends the same packet as 1
; but is eligible for commitment. 2 selects three descriptor packet words.
send: jmpf !y,reject
in y,16
ldx 75
ldx 128
in x,16
shl y,15
jmpf flag,desc
zlp: in null,16
set y,5
jmp idle
desc: ldx 1
ldx 18
in x,16
ldx 47
ldx 51
in x,16
set y,2
.wrap
commit: ; Match the received CRC for a two-byte GET, SET_ADDRESS 30 or CONFIG 1.
jmpf pin,configure
jmp idle side 1
configure: jmp idle side 3
ack: sub y,5
jmpf flag,commit
; Word 63 falls through to word 0 independently of the wrap above.
set y,0
"""

LINE = f""".program seq_line
.config in_shift=right out_shift=right autopull=1 pull_thresh=2 jmp_pin=13 tmr_prescale=0 tmr_reload0={ACK_COMPLETE_CYCLES}
; Split the sixteen-bit token tail after a single bit. Only a PID with
; no following bits can reach the ACK branch.
; Return here after every received packet; only a local TX opens a window.
top: tmr start 0
.wrap_target
hunt: codec hunt
; A transmit always follows a chain push which clears ISR. When the
; window is open, a frame without a PID therefore cannot inherit an ACK.
in codec,8
mov osr,><isr
in codec,1
jmpf flag,handshake
in codec,15
jmpf flag,top
mov y,isr
in codec,1
jmpf flag,token
jmp top
; The expired bit occupies the upper byte of the PID comparison.
handshake: out y,8
mov x,status
shr x,10
ldx 210
jmpf x!=y,top
mov isr,!null
push chain
jmp top
token: codec hunt
jmpf pin,assigned
ldx 16
ldx 0
jmp addr
assigned: set x,30
addr: jmpf x!=y, top
out y,8
set x,0
ldx 105
jmpf x!=y,other
mov isr,null
push chain
out y,2
jmpf !y,top
send: out codec,16
jmp y--,send
jmp finish
other: set x,0
ldx 45
jmpf x!=y,status
set y,4
jmp receive
status: set x,0
ldx 225
jmpf x!=y,top
set y,0
receive: mov isr,><x
in codec,8
push chain
body: mov isr,!null
in codec,16
push chain
jmp y--,body
mov isr,x
in codec,1
submit: push chain
pull block
mov x,osr
jmp !x,top
out codec,16
finish: codec eop
wait 1 event txidle
tmr reload0
.wrap
"""


def images():
    match = pexasm.assemble(MATCH)
    # CRC-16/USB over 2d c3, eight request bytes and their transmitted CRC.
    match.config.update(CRC_CFG=0xef, CRC_POLY_LO=0x8005, CRC_RESID_LO=0x5179)
    return match, pexasm.assemble(LINE)
