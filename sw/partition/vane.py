"""Restricted variable-latency, complementary-byte sensor backend for PEX."""
from . import gateway


def phase(op, side, ticks, *, branch=False):
    # Two side-set bits leave two delay bits. On a taken branch the
    # padding has to execute BEFORE the branch, on every iteration.
    def word(insn, duration):
        return f'{insn} side {side} [{duration-1}]'
    if ticks <= 4:
        return word(op,ticks)
    if branch:
        return word('nop',4)+'\n'+word(op,ticks-4)
    return word(op,4)+'\n'+word('nop',ticks-4)


def sensor(tag, bits, half):
    # The low bits of Y survive the whole retry. Bit 15 is private and
    # never transmitted. The inversion check consumes Y only on success.
    return f""".program vane
.side_set 2
.config in_base=8 jmp_pin=10 ss_base=14 out_base=13 out_count=1 in_shift=left out_shift=right
idle: pull block side 0
mov y, osr side 0
ldx {tag} side 0
ldx 0 side 0
add y, x side 0
pull block side 0
start: mov osr, y side 2
set x, {7+bits} side 2
cmd: {phase('out pins, 1',2,half)}
{phase('jmp x--, cmd',3,half,branch=True)}
mov pins, null side 2
wait 1 gpio 9 side 2
jmp pin, busy side 2
mov isr, null side 2
set x, 15 side 2
read: {phase('nop',3,half)}
in pins, 1 side 2
{phase('jmp x--, read',2,half-1,branch=True)}
mov osr, !isr side 0
out x, 8 side 0
mov y, isr side 0
shr y, 8 side 0
jmp x!=y, bad side 0
add x, 2 side 0
shr x, 8 side 0
jmp !x, good side 0
bad: ldy 255 side 0
good: shl y, 8 side 0
mov isr, y side 0
push block chain side 0
jmp idle side 0
busy: mov x, y side 0
shr x, 15 side 0
jmp !x, retry side 0
ldy 254 side 0
jmp good side 0
retry: ldx 128 side 0
ldx 0 side 0
add y, x side 0
jmp start side 0
"""


def compile_vane(spec):
    allowed = {'transaction','tag','tag_bits','deadline_cycles','min_half','max_half','objective'}
    if set(spec)-allowed:
        raise ValueError('unsupported sensor fields')
    bits, tag = spec.get('tag_bits'),spec.get('tag')
    low, high = spec.get('min_half',3),spec.get('max_half',8)
    deadline = spec.get('deadline_cycles')
    objective = spec.get('objective','fastest')
    if not all(type(x) is int for x in (bits,tag,low,high,deadline)):
        raise ValueError('integer tag, width, deadline and half periods required')
    if not (1 <= bits <= 7 and 0 <= tag < 1<<bits):
        raise ValueError('tag must fit 1..7 bits')
    if not (3 <= low <= high <= 8) or objective not in ('fastest','slowest'):
        raise ValueError('expected half periods 3..8 and fastest or slowest')
    target = gateway()[0]
    trials = []
    for half in range(low,high+1):
        # Both commands, two max conversion delays, one reply. The 80
        # remaining clocks cover target handoff, pad stages and branches.
        bound = (2*(8+bits)+16)*2*half + 2*43 + 80
        trials.append(dict(half=half,bound_cycles=bound,admitted=bound<deadline))
    feasible = [r for r in trials if r['admitted']]
    if not feasible:
        raise ValueError(f"no schedule strictly before {deadline}, best bound {trials[0]['bound_cycles']}")
    choice = feasible[0 if objective=='fastest' else -1]
    sources = (target,sensor(tag,bits,choice['half']))
    import pexasm
    sizes = [len(pexasm.assemble(s).words) for s in sources]
    return sources,dict(choice,words=sizes,deadline_cycles=deadline,dividers=[1,1],
                        period_ps=20000,tag=tag,tag_bits=bits,origin='read address ACK fall',
                        objective=objective,schedules=trials,roles=['I2C target','sensor'])
