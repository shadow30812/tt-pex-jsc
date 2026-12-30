"""Sweep mixed widths and compare the chip model's pad stream to a bitwise oracle."""
from random import Random
import pexasm
from helpers import install, owner, run
from partition import compile_pair
from pexsim import Chip


def check(spec, inputs):
    sources, plan = compile_pair(spec)
    chip = Chip(has_crc=[True, False], has_codec=[False, True])
    for e, source in enumerate(sources):
        install(chip, e, pexasm.assemble(source), CLKDIV_INT=1)
    for v in inputs:
        assert chip.engines[0].tx.host_push(v)
    for pin in (14, 15, 16):
        owner(chip, pin, 3)
    run(chip, 20, 0, 255)
    expected, values, crc = [], iter(inputs), 65535
    for field in spec['fields']:
        value = next(values) if 'input' in field else field['value']
        for i in reversed(range(field['bits'])):
            bit = (value >> i) & 1
            expected.append(bit)
            crc = ((crc << 1) & 65535) ^ (0x1021 if (crc >> 15) ^ bit else 0)
    if 'checksum' in spec:
        expected.extend(int(c) for c in f'{crc:016b}')
    got, edges, selects = [], [], []
    prev = 16
    for tick in range(1, plan['bound_cycles']+6):
        pins = chip.step(8, 255)['uo_out']
        if (prev ^ pins) & 16:
            selects.append(tick)
        if pins & 8 and not prev & 8:
            assert not pins & 16
            got.append((pins >> 5) & 1)
            edges.append(tick)
        prev = pins
    assert len(selects) == 2 and selects[1] <= plan['bound_cycles']
    assert expected == got, (spec, plan, inputs)
    assert max((b-a for a,b in zip(edges,edges[1:])), default=0) == plan['max_edge_spacing']
    pos = 0
    for field, end in zip(spec['fields'], plan['field_cycles']):
        pos += field['bits']
        assert edges[pos-1] <= end
    return len(got)


if __name__ == '__main__':
    rng = Random(1927)
    total = 0
    for width in range(1,17):
        for count in range(5):
            fields = [dict(bits=width, value=rng.randrange(1 << width)),
                      dict(bits=17-width, value=rng.randrange(1 << (17-width)))]
            fields.extend(dict(bits=width, input=True) for _ in range(count))
            rng.shuffle(fields)
            spec = dict(transaction='fields', fields=fields, deadline_cycles=500)
            inputs = [rng.randrange(65536) for _ in range(count)]
            total += check(spec, inputs)
            total += check(dict(spec, checksum='crc16-ccitt'), inputs)
    print(f'160 field frames matched, {total} bits checked')
