"""Small volatile memory targets for simulation. No board or host API."""
from partition import gateway


def eeprom():
    # Tag the pointer with the nonzero slave address. Subsequent PUSH
    # instructions clear ISR, making data distinct even for byte 0xff.
    target = gateway()[0]
    marker = 'mov   isr, null\nwbyte:'
    if target.count(marker) != 1:
        raise ValueError('target template changed')
    target = target.replace(marker,'mov   isr, y\nwbyte:')
    # Y holds the selected byte high. The PC stores pointer parity.
    store = ['.program page', 'mov y, !null']
    for i in range(2):
        j = 1-i
        store.extend(f"""p{i}: pull block
mov x, osr
shr x, 8
jmp !x, data{i}
shr x, 7
jmp !x, address{i}
mov isr, y
push block chain
mov y, ><y
jmp p{j}
address{i}: mov x, osr
shl x, 15
jmpf flag, {'p0' if not i else 'flip1'}
jmp {'flip0' if not i else 'p1'}
flip{i}: mov y, ><y
jmp p{j}
data{i}: mov isr, y
in osr, 8
mov y, isr
jmp p{j}""".splitlines())
    return target, '\n'.join(store)+'\n'


# Mode zero. E0 receives a whole command and dispatches to the store.
# The harness spaces bytes to allow the two FIFO crossings. Full bytes only.
FRONT = """.program front
.config in_base=8 out_base=13 out_count=1 jmp_pin=10 in_shift=left out_shift=left
idle: wait 1 gpio 10
wait 0 gpio 10
mov isr, null
set x, 7
op: wait 1 gpio 9
in pins, 1
wait 0 gpio 9
jmp x--, op
mov y, isr
set x, 3
jmpf x!=y, testwrite
jmp address
testwrite: set x, 2
jmpf x!=y, short
address: set x, 23
addr: wait 1 gpio 9
in pins, 1
wait 0 gpio 9
jmp x--, addr
mov x, isr
shl x, 15
jmpf flag, even
add y, 8
even: set x, 2
jmpf x!=y, oddtest
jmp program
oddtest: set x, 10
jmpf x!=y, short
program: mov isr, y
set x, 7
data: wait 1 gpio 9
in pins, 1
wait 0 gpio 9
jmp x--, data
push block chain
jmp idle
short: shl y, 8
mov isr, y
push block chain
pull block
mov y, osr
send: mov osr, y
set x, 15
bit: out pins, 1
tmr start 12
wait 1 gpio 9
jmpf flag, check
edge: tmr stop
wait 0 gpio 9
jmp x--, bit
jmp send
check: jmpf pin, idle
tmr start 12
wait 1 gpio 9
jmpf flag, check
jmp edge
"""

# Tokens are opcode<<8 | value. Address parity adds 8 to opcodes 2/3.
# PC tracks write enable, Y holds two cells. Only the enabled path mutates Y.
def nor():
    code = ['.program cells','mov y, !null']
    for enabled in (0,1):
        code.extend(f"""next{enabled}: pull block
mov x, osr
shr x, 8
sub x, 2
jmp !x, write{enabled}
sub x, 1
jmp !x, read{enabled}
sub x, 1
jmp !x, status0
sub x, 1
jmp !x, status{enabled}
sub x, 1
jmp !x, enable
sub x, 4
jmp !x, odd{enabled}
sub x, 1
jmp !x, reverse{enabled}
status{enabled}: set x, {2*enabled}
shl x, 8
mov isr, x
jmp reply{enabled}
reverse{enabled}: mov isr, ><y
jmp reply{enabled}
read{enabled}: mov isr, y
reply{enabled}: push block chain
jmp next{enabled}""".splitlines())
    code.extend("""enable: mov isr, null
jmp reply1
odd0:
write0: jmp next0
odd1: mov x, osr
ldx 255
mov x, ><x
and y, x
jmp next0
write1: mov x, osr
ldx 255
and y, x
jmp next0""".splitlines())
    store = '\n'.join(code)+'\n'
    store = store.replace('status0: set x, 0\nshl x, 8\nmov isr, x','status0: mov isr, null')
    return FRONT,store
