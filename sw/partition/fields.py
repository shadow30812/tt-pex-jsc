"""Compile an ordered, MSB-first bit frame with per-field deadlines.

Each literal can live independently in either engine. E0 also consumes
the live input words and computes the optional checksum. E1 owns SCK.
"""
from itertools import product

import pexasm
from pexsim import Chip, regs


def validate(spec):
    fields = spec.get('fields')
    if not isinstance(fields, list) or not 1 <= len(fields) <= 10:
        raise ValueError('supply 1..10 fields')
    if spec.get('checksum', 'none') not in ('none', 'crc16-ccitt'):
        raise ValueError('unknown field checksum')
    if 'max_edge_cycles' in spec and (type(spec['max_edge_cycles']) is not int or spec['max_edge_cycles'] < 1):
        raise ValueError('max_edge_cycles must be positive')
    for i, f in enumerate(fields):
        if not isinstance(f, dict) or set(f)-{'bits', 'value', 'input', 'by'}:
            raise ValueError(f'field {i}: unknown field description')
        n = f.get('bits')
        if type(n) is not int or not 1 <= n <= 16:
            raise ValueError(f'field {i}: bits must be 1..16')
        if 'input' in f:
            if f['input'] is not True or 'value' in f:
                raise ValueError(f'field {i}: choose a literal or one input word')
        elif type(f.get('value')) is not int or not 0 <= f['value'] < 1 << n:
            raise ValueError(f'field {i}: value does not fit {n} bits')
        if 'by' in f and (type(f['by']) is not int or f['by'] <= 0):
            raise ValueError(f'field {i}: by must be a positive clock count')
    if sum('input' in f for f in fields) > 4:
        raise ValueError('fifth live field exceeds four preloaded FIFO words')
    return fields


def generate(fields, placement, crc):
    a = ['.program prepare', '.config in_base=8']
    if crc:
        a += ['crc preset ccitt', 'crc init']
    a.append('wait 1 pin 0')
    b = ['.program wire', '.side_set 2',
         '.config in_base=8 ss_base=14 out_base=16 out_count=1 out_shift=left',
         'wait 1 pin 0 side 2']
    for i, field in enumerate(fields + ([dict(bits=16)] if crc else [])):
        n = field['bits']
        side = 2 if i == 0 else 0
        if i == len(fields):
            a += ['mov isr, crc', 'push block chain']
        else:
            if 'value' in field:
                x = field['value']
                if crc or placement[i] == 0:
                    a += [f'ldx {x >> 8}', f'ldx {x & 255}']
            else:
                a += ['pull block', 'mov x, osr']
            if crc:
                a.append(f'crc feed {n}')
            if placement[i] == 0:
                if n != 16:
                    a.append(f'shl x, {16-n}')
                a += ['mov isr, x', 'push block chain']
            else:
                word = field['value'] << (16-n)
                b += [f'ldx {word >> 8} side {side}', f'ldx {word & 255} side {side}',
                      f'mov osr, x side {side}']
        if i == len(fields) or placement[i] == 0:
            b.append(f'pull block side {side}')
        b += [f'set x, {n-1} side 0', f'f{i}: out pins, 1 side 0 [1]',
              f'jmp x--, f{i} side 1 [1]']
    return tuple('\n'.join(src)+'\n' for src in (a+['halt'], b+['nop side 0', 'halt side 2']))


def profile(pair, fields, fill, crc):
    chip = Chip(has_crc=[True, False], has_codec=[False, True])
    for e, fw in enumerate(pair):
        if not chip.load(e, fw.words):
            raise ValueError('cannot load field program')
        for k, v in fw.config.items():
            chip.write_reg(regs.eng(e, k), v)
    for f in fields:
        if 'input' in f:
            chip.write_reg(regs.eng(0, 'TXFIFO'), fill)
    for pin in (14, 15, 16):
        group, slot = divmod(pin, 5)
        reg = regs.GLOBAL[f'PIN_OWNER{group}']
        chip.write_reg(reg, chip.read_reg(reg) | (3 << (3*slot)))
    chip.write_reg(regs.GLOBAL['CTRL'], 3)
    for e in (0, 1):
        chip.write_reg(regs.eng(e, 'DBG'), 0)
    for _ in range(16):
        prev = chip.step(0, 255)['uo_out']
    edges, peak = [], 0
    for tick in range(1, 1025):
        out = chip.step(8, 255)['uo_out']
        peak = max(peak, len(chip.engines[1].tx))
        if out & 8 and not prev & 8 and not out & 16:
            edges.append(tick)
        if out & 16 and not prev & 16:
            if any(e.tx or e.rx for e in chip.engines):
                raise ValueError('unconsumed field data')
            ends, pos = [], 0
            for f in fields:
                pos += f['bits']
                ends.append(edges[pos-1]+2)
            if len(edges) != pos + 16*crc:
                raise ValueError('clock count disagrees with frame length')
            return tick+2, peak, ends, max((b-a for a,b in zip(edges,edges[1:])), default=0)
        prev = out
    raise ValueError('field transfer stalled for 1024 cycles')


def candidates(spec):
    fields = validate(spec)
    crc = spec.get('checksum') == 'crc16-ccitt'
    # Every loop counter and CRC feed length is constant. No input bit
    # controls a branch, a divider or the number of FIFO operations.
    for where in product(*[(0,) if 'input' in f else (0, 1) for f in fields]):
        pair = generate(fields, where, crc)
        try:
            fw = [pexasm.assemble(s) for s in pair]
        except pexasm.AsmError:
            yield pair, {}
            continue
        end, peak, ends, gap = profile(fw, fields, 0, crc)
        failed = next((f'field {i} finishes by {t}, budget {f["by"]}'
                       for i,(f,t) in enumerate(zip(fields, ends)) if 'by' in f and t > f['by']), None)
        if not failed and gap > spec.get('max_edge_cycles', gap):
            failed = f"edge spacing {gap} exceeds {spec['max_edge_cycles']} cycles"
        yield pair, dict(bound_cycles=end, peak=peak, field_cycles=ends, placement=list(where),
                         max_edge_spacing=gap, violation=failed, dividers=[1,1], period_ps=20000,
                         origin='G8 rising to CS release, live fields preloaded',
                         roles=['live fields and checksum', 'mode 0 serializer'])
