"""Independent pad receivers and stock decoder checks for the non-SPI draw."""
import json
from pathlib import Path
import sys

from bench.sigrok_check import decode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/blind"))
from diverse import draw


def edges(raw, mask=1):
    return [i for i in range(1, len(raw)) if (raw[i] ^ raw[i-1]) & mask]


def pd(raw):
    # Initial falling edge enables the driver. Recover BMC from the next rise.
    start, *rest = edges(raw)[1:]
    assert raw[start] == 1
    ticks = [round((i - start) * 3 / 250) for i in rest]
    assert all(abs((i - start) * 3 - t * 250) <= 12 for i, t in zip(rest, ticks))
    assert ticks == sorted(set(ticks)) and ticks[-1] == 298
    assert [t for t in ticks if not t % 2] == list(range(2, 299, 2))
    bits = [int(t in ticks) for t in range(1, 298, 2)]
    assert bits[:64] == [0, 1]*32
    symbols = [sum(b << j for j, b in enumerate(bits[i:i+5])) for i in range(64, 149, 5)]
    assert symbols[:4] == [24, 24, 24, 17] and symbols[-1] == 13
    # Fixed known-answer vector for header 0041 and CRC a8bb6cbb, low nibble first.
    assert symbols[4:-1] == [9, 10, 30, 30, 23, 23, 26, 14, 23, 23, 18, 22]


def tag(raw):
    transitions = edges(raw)
    origin = transitions[0] + 12800
    assert all((t-origin) % 12800 == 0 for t in transitions)
    pairs = [raw[origin+6400+i*25600:origin+25600+i*25600:12800] for i in range(64)]
    assert all(pair in (b'\0\1', b'\1\0') for pair in pairs)
    bits = [pair[1] for pair in pairs]
    assert bits[:9] == [1]*9 and bits[-1] == 0
    rows = [bits[i:i+5] for i in range(9, 59, 5)]
    assert all(sum(row) % 2 == 0 for row in rows)
    assert all(sum(col) % 2 == 0 for col in zip(*rows, bits[59:63]))
    assert int(''.join(str(b) for row in rows for b in row[:4]), 2) == 0x123456789A


def sd(raw):
    clock = edges(raw, 2)[1:]
    assert len(clock) == 272 and raw[clock[0]] & 2
    assert all(b-a == 100 for a, b in zip(clock, clock[1:]))
    assert set(edges(raw)) <= set(clock[1::2])
    bits = ''.join(str(raw[t] & 1) for t in clock[::2])
    assert bits == '1'*80 + f'{0x400000000095:048b}' + '1'*8


CASES = {
    'usb_power_delivery': (pd, 'cc1=0', ['SOP', 'H:0041', '(r2) SNK[0]: GOOD CRC', 'CRC:a8bb6cbb', 'EOP']),
    'em4100': (tag, 'data=0:polarity=active-low', ['Tag: 123456789A']),
    'sdcard_sd': (sd, 'cmd=0:clk=1', ['Command: GO_IDLE_STATE (0)', 'Argument: 0x00000000',
                                      'CRC: 0x4a', 'CMD0 (GO_IDLE_STATE): Reset all SD cards']),
}


def check(folder, cases):
    failed = []
    for name, (receiver, options, labels) in cases.items():
        try:
            path = folder / (name + '.bin')
            text = decode(path, name + ':' + options, 50_000_000)
            path.with_suffix('.txt').write_text(text)
            receiver(path.read_bytes())
            lines = iter(line.partition(': ')[2] for line in text.splitlines())
            for label in labels:
                assert label in lines, label
            print('PASS', name, labels)
        except Exception as exc:
            print('FAIL', name, repr(exc))
            failed.append(name)
    if failed:
        raise ValueError(f'Failed transactions: {failed}')


if __name__ == '__main__':
    digest, selection = draw(json.loads((ROOT / 'tools/blind/diverse-round.json').read_text()))
    assert digest == '42021c29ee982123aed9b6a1449eb34d10e97e78559f4c30b14f2e2fe014e54c'
    assert selection == list(CASES)
    check(Path(sys.argv[1]), CASES)
