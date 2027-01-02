"""Lower a bounded serial peripheral description onto the frozen I2C gateway."""
import pexasm
from . import gateway
from .vane import phase


def integer(n, low, high, field):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f'{field} must be an integer in {low}..{high}')
    return n


def parse(spec):
    fields = {'transaction','command','width','order','check_xor','result_xor',
              'timeout','retry','half','deadline_cycles'}
    if set(spec) != fields or spec['transaction'] != 'wire':
        raise ValueError('expected exactly ' + ', '.join(sorted(fields)))
    cmd = spec['command']
    if not isinstance(cmd,str) or not 1 <= len(cmd) <= 15 or set(cmd)-set('01abcdefgh'):
        raise ValueError('command must use 1..15 literal or selector bits')
    slots = [(k,ord(c)-97) for k,c in enumerate(cmd) if c not in '01']
    if not slots:
        raise ValueError('include one selector slice')
    start, first = slots[0]
    size = len(slots)
    reverse = slots[-1][1] < first
    if any(slot != (start+i,first+(-i if reverse else i)) for i,slot in enumerate(slots)):
        raise ValueError('selector slice must be contiguous in either direction')
    w = integer(spec['width'],1,8,'width')
    if spec['order'] not in ('msb','lsb'):
        raise ValueError('order must be msb or lsb')
    if spec['check_xor'] is not None:
        integer(spec['check_xor'],0,2**w-1,'check_xor')
    integer(spec['result_xor'],0,255,'result_xor')
    integer(spec['timeout'],12,63,'timeout')
    integer(spec['retry'],0,1,'retry')
    integer(spec['half'],3,8,'half')
    integer(spec['deadline_cycles'],1,65535,'deadline_cycles')
    return start, first, size, reverse


def compile_wire(spec):
    start, first, size, reverse = parse(spec)
    cmd, w, half = spec['command'],spec['width'],spec['half']
    check, flip = spec['check_xor'],spec['result_xor']
    count = w if check is None else 2*w
    attempts = 1 + spec['retry']
    # Charge both worst conversion waits, one data phase, and a fixed
    # allowance for the FIFO handoff and non-loop instructions.
    bound = 2*half*(attempts*len(cmd)+count) + attempts*spec['timeout'] + 112
    if bound >= spec['deadline_cycles']:
        raise ValueError(f'wire schedule bound {bound} violates strict deadline')
    lines = ['.program wire', '.side_set 2',
             '.config in_base=8 jmp_pin=10 ss_base=14 out_base=13 out_count=1 '
             'in_shift=left out_shift=right clkdiv_int=1']

    def emit(*ops, side=0):
        lines.extend(f'{op} side {side}' for op in ops)

    def const(reg,value):
        emit(f'ld{reg} {value >> 8}',f'ld{reg} {value & 255}')

    # Put the first command bit at bit zero, keeping bit 15 for retry.
    emit('idle: pull block','mov y, '+('::' if reverse else '')+'osr')
    offset = 15-first if reverse else first
    if offset:
        emit(f'shr y, {offset}')
    if offset+size < (16 if reverse else 8):
        emit(f'shl y, {16-size}',f'shr y, {16-size}')
    if start:
        emit(f'shl y, {start}')
    constant = sum(1<<i for i,b in enumerate(cmd) if b=='1')
    if constant:
        const('x',constant)
        emit('add y, x')
    emit('pull block')
    emit('attempt: mov osr, y',f'set x, {len(cmd)-1}',side=2)
    lines.extend(['send: '+phase('out pins, 1',2,half),
                  phase('jmp x--, send',3,half,branch=True)])
    emit('mov pins, null',f"tmr start {spec['timeout']}",'wait 1 gpio 9',
         'jmp flag, timeout','jmp pin, busy','mov isr, null',f'set x, {count-1}',side=2)
    lines.append('sample: '+phase('nop',3,half))
    emit('in pins, 1',side=2)
    lines.append(phase('jmp x--, sample',2,half-1,branch=True))
    if spec['order']=='lsb':
        emit('mov x, ::isr')
        if count<16:
            emit(f'shr x, {16-count}')
        emit('mov osr, x',f'out y, {w}')
        if check is not None:
            emit(f'out x, {w}')
    else:
        emit('mov osr, isr')
        if check is not None:
            emit(f'out x, {w}')
        emit(f'out y, {w}')
    if check is not None:
        emit('xor x, y','mov osr, y')
        const('y',check)
        emit('jmp x!=y, invalid','mov y, osr')
    if flip:
        const('x',flip)
        emit('xor y, x')
    emit('jmp deliver')
    if check is not None:
        emit('invalid: mov y, null','ldy 255','jmp deliver')
    emit('timeout: mov y, null','ldy 253','jmp deliver')
    if attempts==2:
        emit('busy: mov x, y','shr x, 15','jmp !x, retry')
    else:
        emit('busy: nop')
    emit('mov y, null','ldy 254')
    emit('deliver: shl y, 8','mov isr, y','push block chain','jmp idle')
    if attempts==2:
        emit('retry: ldx 128','ldx 0','add y, x','jmp attempt')
    sources = gateway()[0], '\n'.join(lines)+'\n'
    sizes = [len(pexasm.assemble(src).words) for src in sources]
    if max(sizes)>64:
        raise ValueError('instruction memory exceeded')
    return sources,dict(words=sizes,dividers=[1,1],bound_cycles=bound,
                        deadline_cycles=spec['deadline_cycles'],period_ps=20000,
                        attempts=attempts,roles=['I2C target','bounded peripheral'])
