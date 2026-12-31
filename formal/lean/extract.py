"""Generate Lean Boolean circuits from Yosys JSON modules."""
import json
from pathlib import Path
import sys

GATES = {
    '$_AND_': '({A} && {B})', '$_OR_': '({A} || {B})',
    '$_XOR_': '({A} ^^ {B})', '$_NOT_': '(!{A})',
    '$_MUX_': '(if {S} then {B} else {A})',
}


def generate(path, name, regs, outputs, *, inputs=None, top=None, next_ports=()):
    mod = json.loads(path.read_text())['modules'][top or 'pex_' + name]
    nets = mod['netnames']
    params, signals, drivers, dffs = [], {'0': 'false', '1': 'true'}, {}, {}
    clock, = mod['ports']['clk']['bits']
    if name == 'barrier':
        engines = [mod['cells'][f'g_eng[{k}].u_eng'] for k in range(2)]
        for port, net in [('sync_mask', 'smask'), ('sync_arrived', 'arrived'),
                          ('sync_release', 'release_e')]:
            bits = [b for e in engines for b in e['connections'][port]]
            if bits != nets[net]['bits']:
                raise ValueError('barrier wiring changed: ' + port)
    for port in (list(mod['ports']) + regs if inputs is None else inputs):
        if port == 'clk' or port in outputs:
            continue
        if inputs is None and port not in regs and mod['ports'][port]['direction'] != 'input':
            raise ValueError(port)
        bits = nets[port]['bits']
        arg = port.replace('[', '').replace(']', '')
        params.append(f'({arg} : BitVec {len(bits)})')
        for i, b in enumerate(bits):
            if b in signals:
                raise ValueError('aliased state/input')
            signals[b] = f'({arg}.getLsbD {i})'
    for cell in mod['cells'].values():
        typ = cell['type']
        # The two hierarchical modules have unexpanded sibling cells. Any
        # unsupported dependency reached during emit() still fails closed.
        if inputs is not None and typ not in GATES and typ != '$_DFF_P_':
            continue
        pins = {k: v[0] for k, v in cell['connections'].items() if len(v) == 1}
        if len(pins) != len(cell['connections']):
            raise ValueError('expected single-bit gates')
        if typ == '$_DFF_P_' and pins['C'] == clock:
            if pins['Q'] in dffs:
                raise ValueError('duplicate register')
            dffs[pins['Q']] = pins['D']
        elif typ in GATES:
            y = pins.pop('Y')
            if inputs is not None and y in signals:
                continue  # explicit combinational cutpoint
            if y in drivers or y in signals:
                raise ValueError('duplicate driver')
            drivers[y] = typ, pins
        else:
            raise ValueError(typ)
    if inputs is None and set(dffs) != {b for reg in regs for b in nets[reg]['bits']}:
        raise ValueError('unaccounted state')
    # Every use of an undefined input gets an independent symbolic bit.
    unknown = 0
    lines = []

    def emit(b):
        nonlocal unknown
        if b == 'x':
            unknown += 1
            return f'(undefBits.getLsbD {unknown-1})'
        if b not in signals:
            typ, pins = drivers[b]
            expr = GATES[typ].format(**{k: emit(v) for k, v in pins.items()})
            signals[b] = f'w{b}'
            lines.append(f'  let w{b} := {expr}')
        return signals[b]

    result = []
    for field in outputs + regs:
        bits = nets[field]['bits']
        # Yosys lists the least significant bit first, Lean concatenates MSB first.
        result.extend(emit(dffs[b] if field in regs or field in next_ports else b) for b in bits)
    if unknown > 256:
        raise ValueError('too many unknowns')
    params.append('(undefBits : BitVec 256)')
    print('noncomputable def rtl_' + name, *params, f': BitVec {len(result)} :=')
    print(*lines, sep='\n')
    print('  ' + ' ++ '.join('BitVec.ofBool ' + b for b in reversed(result)) + '\n')


if __name__ == '__main__':
    root = Path(sys.argv[1])
    print('import Std\nset_option maxRecDepth 16000\nset_option maxHeartbeats 8000000')
    print('set_option linter.unusedVariables false\n')
    generate(root / 'clkdiv.json', 'clkdiv', ['cnt', 'acc'], ['tick'])
    generate(root / 'fifo.json', 'fifo', ['wp', 'rp'] + [f'mem[{i}]' for i in range(4)],
             ['level', 'full', 'empty', 'dout'])

    generate(root / 'crc.json', 'crc', ['r'], ['match', 'busy', 'room'],
             inputs='rst op_init width_m1 init_ones poly resid r q qc'.split())
    generate(root / 'crc.json', 'queue', ['q', 'qc'], [], top='pex_crc',
             inputs='rst feed feed_bits feed_n q qc'.split())
    generate(root / 'pins.json', 'pins', [], ['uio_out', 'uio_oe', 'uo_pins'],
             inputs='rst eng_out eng_dir owner od inv gpio_out gpio_oe'.split(),
             next_ports=('uio_out', 'uio_oe', 'uo_pins'))
    generate(root / 'barrier.json', 'barrier', [], ['release_e'],
             inputs=['arrived', 'smask'], top='tt_um_shadow30812_pex')
    for name in ['engine0', 'engine1']:
        generate(root / (name + '.json'), name, ['sync_arr', 'sync_go'], ['sync_arrived'],
                 top='pex_engine',
                 inputs=('rst en restart halt stepping sync_release sync_arr sync_go '
                         'exec blocked is_sync retire').split())
