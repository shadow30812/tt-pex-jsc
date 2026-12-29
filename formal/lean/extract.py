"""Generate Lean Boolean circuits from the two Yosys JSON modules."""
import json
from pathlib import Path
import sys

GATES = {
    '$_AND_': '({A} && {B})', '$_OR_': '({A} || {B})',
    '$_XOR_': '({A} ^^ {B})', '$_NOT_': '(!{A})',
    '$_MUX_': '(if {S} then {B} else {A})',
}


def generate(path, name, regs, outputs):
    mod = json.loads(path.read_text())['modules']['pex_' + name]
    nets = mod['netnames']
    params, signals, drivers, dffs = [], {'0': 'false', '1': 'true'}, {}, {}
    clock, = mod['ports']['clk']['bits']
    for port in list(mod['ports']) + regs:
        if port == 'clk' or port in outputs:
            continue
        if port not in regs and mod['ports'][port]['direction'] != 'input':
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
        pins = {k: v[0] for k, v in cell['connections'].items() if len(v) == 1}
        if len(pins) != len(cell['connections']):
            raise ValueError('expected single-bit gates')
        if typ == '$_DFF_P_' and pins['C'] == clock:
            if pins['Q'] in dffs:
                raise ValueError('duplicate register')
            dffs[pins['Q']] = pins['D']
        elif typ in GATES:
            y = pins.pop('Y')
            if y in drivers or y in signals:
                raise ValueError('duplicate driver')
            drivers[y] = typ, pins
        else:
            raise ValueError(typ)
    if set(dffs) != {b for reg in regs for b in nets[reg]['bits']}:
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
        result.extend(emit(dffs[b] if field in regs else b) for b in bits)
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
