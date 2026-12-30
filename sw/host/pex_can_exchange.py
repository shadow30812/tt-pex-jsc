"""Build a scheduled classic CAN request/response station for the frozen PEX.

One pair of images receives a data frame, ACKs it, returns a fixed data
frame and listens again. TX owns a reserved response slot. The independent
contender image remains the right choice for multi-master arbitration.

At 50 MHz route TX G0 to E1 and virtual verdict G19 to E0. G3 senses
the resolved bus. This image accepts standard data frames of DLC 0..8.
Responses must fit three words after stuffing. IRQ bits are sticky events:
0 RX ACK sent, 1 receive reject, 2 TX error counted, 3 bus-off, 6 passive.
IRQ 4 is a transient CRC handshake. Bus-off requires a management reset.
There is no RX error counter, payload delivery or full CAN fault machine.
The sender checks delimiter/ACK/delimiter, not EOF or body collisions.
"""
import pexasm

from host.pex_can_contender import stuffed_frame

LINE = """.program exchange_line
.config autopush=1 push_thresh=15 chain_out=1 in_shift=left in_base=3 set_base=0 set_count=1 jmp_pin=19 tmr_reload0=550 tmr_reload1=400 clkdiv_int=2 out_base=0 out_count=1 out_shift=left autopull=1 pull_thresh=16
set pins, 1
set pindirs, 1
; Auto-push header and CRC. Shorter fields need explicit pushes.
start: codec hunt
in codec, 15
in codec, 4
mov y, isr
push chain
mov x, y
sub x, 9
shr x, 15
jmp !x, invalid
jmp count
data: in codec, 8
push chain
count: jmp y--, data
check: in codec, 15
in codec, 1
mov x, isr
irq take 4
jmp !x, bad
tmr start 2
wait 1 event rxerr
jmpf flag, verdict
jmp bad
verdict: jmpf pin, ack
bad: mov isr, null
push chain
invalid: irq set 1
jmp quiet
; Send the delimiter bit as acceptance, then ACK for 25 two-clock ticks.
ack: push chain [1]
set pins, 0 [15]
nop [8]
set pins, 1
irq set 0
.wrap_target
; Require eleven recessive bits before sending, eight before hunting.
quiet: codec rxoff
wait 1 gpio 3
jmpf pin, transmit
tmr reload1
jmp armed
transmit: tmr reload0
armed: wait 0 gpio 3
jmpf flag, dispatch
tmr stop
jmp quiet
dispatch: jmpf pin, send
jmp start
send: pull
set x, 0
ldx {count}
bit: out pins, 1 [15]
jmp x--, bit [8]
; Sample the CRC delimiter and ACK. E0 reads the ACK delimiter directly.
set pins, 1 [12]
in pins, 1 [15]
nop [8]
in pins, 1
push chain [8]
jmpf pin, tail [1]
; Active missing ACK. 14 + 1 + 9*15 ticks drive six dominant bits.
set pins, 0 [13]
set x, 8
err: jmp x--, err [14]
set pins, 1
jmp quiet
tail: nop [11]
.wrap
"""

CHECK = """.program exchange_crc
.config jmp_pin=3 set_base=19 set_count=1 tmr_reload0=950 autopull=1 pull_thresh=16 autopush=1 push_thresh=16 chain_out=1
crc preset can
.wrap_target
start: set pins, 0
crc init
out x, 16
crc feed 15
set y, 7
and x, y
jmp x--, dlc
set pins, 1
dlc: out x, 16
crc feed 4
mov y, x
sub x, 9
shr x, 15
jmp !x, start
jmp count
data: out x, 16
crc feed 8
count: jmp y--, data
check: out x, 16
crc feed 15
crc check
jmpf flag, ready
set pins, 0 [3]
ready: irq set 4
out x, 16
jmp !x, start
mov y, isr
retry:
{feed}
; X is 10 for a clean ACK, 11 for missing and 0x for a form error.
; JMP X-- decrements on both branches. Only 11 leaves a zero at error.
out x, 16 [6]
sub x, 2
jmp x--, error
nop [15]
jmpf pin, success
error: jmp x--, form
mov x, y
shr x, 7
jmp x--, passive
; Lower G19 just long enough for E1 to send an active error flag.
set pins, 0 [15]
form: irq set 2
set pins, 1
add y, 8
mov x, y
shr x, 7
jmp !x, retry
shr x, 1
jmp !x, passive
irq set 3
halt
; At TEC >=128 a lone missing ACK no longer adds eight. Hold the
; next FIFO word for 19 bit times including eight suspend bits.
passive: irq set 6
tmr reload0
wait 1 event timer
jmp retry
success: jmpf !y, done
sub y, 1
done: mov isr, y
.wrap
"""


def images(identifier, payload):
    """Return fully configured E0 and E1 programs for a fixed response."""
    wire, _ = stuffed_frame(identifier, payload)
    if len(wire) > 48:
        raise ValueError(f'stuffed response needs {len(wire)} bits, exchange limit is 48')
    feed = []
    for offset in range(0, len(wire), 16):
        value = int(wire[offset:offset + 16].ljust(16, '0'), 2)
        feed.extend([f'ldx {value >> 8}', f'ldx {value & 255}', 'in x, 16'])
    e0 = pexasm.assemble(CHECK.format(feed='\n'.join(feed)))
    e1 = pexasm.assemble(LINE.format(count=len(wire)-1))
    e1.config.update(CDC_CTRL=0x531, CDC_BITP=800, CDC_PINS=(3 << 5) | 14)
    return e0, e1
