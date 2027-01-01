"""Explore fixed SPI frames. The inactive engine is represented by None."""
from binascii import crc_hqx

import pexasm
from . import schedule, serial_sources
from .packed import candidates


def inline(block, repeats):
    code = ['.program local_spi', '.side_set 2',
            '.config in_base=8 out_count=1 ss_base=14 out_base=16 out_shift=left',
            'wait 1 pin 0 side 2']
    if repeats > 1:
        code += [f'set y, {repeats-1} side 2']
    for i in range(0, len(block), 2):
        chunk = block[i:i+2]
        side = 2 if not i and repeats == 1 else 0
        label = 'again: ' if not i else ''
        code += [f'{label}ldx {chunk[0]} side {side}',
                 f'ldx {chunk[1] if len(chunk)==2 else 0} side {side}',
                 f'mov osr, x side {side}', f'set x, {8*len(chunk)-1} side 0',
                 f'b{i}: out pins, 1 side 0 [1]', f'jmp x--, b{i} side 1 [1]',
                 'nop side 0']
    if repeats > 1:
        code.append('jmp y--, again side 0')
    code.append('halt side 2')
    cycles = repeats*(32*len(block)+5*((len(block)+1)//2))
    cycles += repeats+1 if repeats > 1 else 0
    return (None, '\n'.join(code)+'\n'), dict(
        packing='inline', repeats=repeats, peak=0, empty_waits=0, bound_cycles=cycles+7)


def options(data):
    n = len(data)
    for width in range(1, min(n,16)+1):
        repeats = n//width
        if repeats <= 32 and data[:width]*repeats == data:
            yield inline(data[:width],repeats)
    for k in range(1,min(16,n)+1):
        yield serial_sources(data,k,'spi'), dict(schedule(n,k,'spi'),packing='bytes')
    if n >= 2:
        yield from candidates(data)


def optimize(payload, deadline, *, checksum=False, objective='engines'):
    """Minimize a named resource and report the nondominated alternatives."""
    if type(payload) is not bytes or not 1 <= len(payload) <= 48:
        raise ValueError('expected 1..48 bytes')
    if type(deadline) is not int or deadline <= 0 or type(checksum) is not bool:
        raise ValueError('invalid deadline or checksum flag')
    keys = ('engines','max_words','total_words','cycles','peak')
    if objective not in keys:
        raise ValueError('unknown objective')
    data = payload + (crc_hqx(payload,65535).to_bytes(2,'big') if checksum else b'')
    accepted = []
    rejected = []
    for sources, plan in options(data):
        try:
            words = [len(pexasm.assemble(s).words) if s else 0 for s in sources]
        except pexasm.AsmError as exc:
            if 'IMEM holds 64' not in str(exc.errors[0]):
                raise
            rejected.append([plan['packing'],'capacity'])
            continue
        if plan['bound_cycles'] > deadline:
            rejected.append([plan['packing'],'deadline',plan['bound_cycles']])
            continue
        cost = (sum(bool(w) for w in words),max(words),sum(words),plan['bound_cycles'],plan['peak'])
        accepted.append((cost,sources,dict(plan,words=words)))
    if not accepted:
        raise ValueError(f'no placement meets capacity and deadline {deadline}: {rejected}')
    costs = sorted(set(row[0] for row in accepted))
    frontier = [dict(zip(keys,c)) for c in costs
                if not any(d != c and all(x <= y for x,y in zip(d,c)) for d in costs)]
    cost,sources,plan = min(accepted,key=lambda row:(row[0][keys.index(objective)],row[0]))
    return sources, dict(plan,frontier=frontier,objective=objective,rejected=rejected,
                         feasible=len(accepted),cost=dict(zip(keys,cost)))
