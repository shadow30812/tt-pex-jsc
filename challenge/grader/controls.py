"""Exercise the independent scorer on synthetic pad traces without any firmware."""
from judge import Peer, cases, check_row


def replay(row, mutation=None):
    peer = Peer()
    peer.row = row
    row['A'] = 100
    t = 104

    def hold(pads, count):
        nonlocal t
        for _ in range(count):
            t += 1
            peer.sample(t, pads)

    for i, delay in enumerate(row['delays']):
        hold(4, 3)
        for bit in f"{row['selector']:08b}"[::-1] + '101':
            value = int(bit) ^ int(mutation == 'command')
            hold(4 + value, 4)
            hold(6 + value, 2 if mutation == 'clock' else 4)
        hold(4, delay + 4)
        if i >= row['busy']:
            for _ in range(16):
                hold(6, 3)
                hold(4, 4)
            bits = row['attempts'][i]['reply_bits']
            assert ''.join(map(str, bits)) == f"{row['measurement']:08b}{row['check']:08b}"
        hold(0, 10)
    row['observed'] = row['expected']
    check_row(row, [[50, 'tx_pop', row['selector']], [103, 'tx_pop', 65535],
                    [740 if mutation == 'late' else t, 'chain_push',
                     row['expected'] << 8 | int(mutation == 'low byte')]])


if __name__ == '__main__':
    for case in cases():
        replay(case)
    for mode in ('command', 'clock', 'late', 'low byte'):
        try:
            replay(next(cases()), mode)
        except AssertionError as exc:
            print(mode, 'rejected', exc)
        else:
            raise AssertionError(mode)
