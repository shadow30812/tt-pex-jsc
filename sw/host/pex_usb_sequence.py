"""Scheduled USB control script for address 30. The CRC selectors are
specific to these requests and do not uniquely identify arbitrary SETUPs.
Use the exact-match responders for general negative tests.
"""
import pexasm

MATCH = """.program seq_match
.side_set 2 opt
.config ss_base=13 autopush=1 push_thresh=16 chain_out=1 autopull=1 pull_thresh=16 out_shift=right set_base=13 set_count=2 jmp_pin=13
.wrap_target
; Each message starts with 0 (IN), ffff (ACK), or token PID + data PID.
; Combine the SETUP tag and all five words in the USB residue check.
idle: crc init
out x,16,crc
jmp !x,send
add x,1
jmpf flag,ack
set y,4
and y,x
jmpf !y,status
loop: out x,16,crc
jmp y--,loop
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
status: out y,16
jmpf !y,verify
jmp drop
verify: ldy 75
ldy 226
jmpf x!=y,drop
set y,0
mark: out x,16
jmp !x,cancel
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
jmp idle
commit: ; Match the received CRC for a two-byte GET, SET_ADDRESS 30 or CONFIG 1.
jmpf pin,configure
jmp idle side 1
configure: jmp idle side 3
ack: sub y,5
jmpf flag,commit
set y,0
.wrap
"""

LINE = """.program seq_line
.config in_shift=right out_shift=right autopull=1 pull_thresh=2 jmp_pin=13
.wrap_target
; Split the sixteen-bit token tail after a single bit. Only a PID with
; no following bits can reach the ACK branch.
top: codec hunt
in codec,8
jmpf flag,top
mov osr,><isr
in codec,1
jmpf flag,handshake
in codec,15
mov y,isr
in codec,1
jmpf flag,token
.wrap
handshake: out y,8
set x,0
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
mov isr,!null
in codec,1
jmpf flag,submit
mov isr,null
submit: push chain
out x,16
jmp !x,top
ldx 210
ldx 128
mov osr,x
out codec,16
finish: codec eop
wait 1 event txidle
"""


def images():
    match = pexasm.assemble(MATCH)
    # CRC-16/USB over 2d c3, eight request bytes and their transmitted CRC.
    match.config.update(CRC_CFG=0xef, CRC_POLY_LO=0x8005, CRC_RESID_LO=0x5179)
    return match, pexasm.assemble(LINE)
