"""Compare generated CAN bit strings with an independent encoder before RTL."""
from can_ref import wire_bits
from host.pex_can_contender import sources


def check(identifier, payload):
    (arb, producer), plan = sources(identifier, payload)
    setup = arb.split('arb: out y, 1')[0].strip().splitlines()
    count = 1 + int(next(line for line in reversed(setup) if line.startswith('set x,')).split(', ')[1])
    head = [int(line.split()[1]) for line in setup if line.startswith('ldy ')]
    body = [int(line.split()[1]) for line in producer.splitlines() if line.startswith('ldx ')]
    bits = int(arb.split('body: out pins')[0].strip().splitlines()[-1].split()[1])+1
    expected = ''.join(map(str, wire_bits(identifier, payload)))
    encoded = ''.join(f'{x:08b}' for x in head)[:count] + ''.join(f'{x:08b}' for x in body)[:bits]
    assert len(head) == 2 and count <= 16 and len(body) == 2*((bits+15)//16) <= 14
    assert encoded+'1'*10 == expected, (identifier, payload.hex())
    assert plan['bound_cycles'] == len(expected)*50
    return len(body)//2


if __name__ == '__main__':
    counts = []
    for identifier in range(2048):
        for length in range(9):
            for pattern in (bytes(8), b'\xff'*8, bytes.fromhex('00ff55aa7e81f00f')):
                counts.append(check(identifier, pattern[:length]))
    print(len(counts), 'generated encodings checked, body words', min(counts), 'to', max(counts))
