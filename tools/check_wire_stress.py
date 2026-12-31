"""Audit the five pin-test captures without a simulator or a PDK."""
import argparse
import itertools
import json
from pathlib import Path


def check(directory):
    def read(kind):
        return json.loads((directory / f'stress-{kind}.json').read_text())

    profiles = list(itertools.product(range(38, 43), (0, 4, 10, 18, 28), (0, 2)))
    uart = read('uart')
    assert uart['sent'] == 0x55 and uart['bad_stop'] == [0xa5, 1] and uart['probe'] == 0x3c
    for mode, rows in [('stock', uart['rows']), ('rate', read('rate')), ('trained', read('retimed'))]:
        assert [(r['bit'], r['rise'], r['jitter']) for r in rows] == profiles
        assert all(r['probe'] == 0x96 for r in rows)
        if mode == 'trained':
            for r in rows:
                a, b = r['widths']
                assert b - a == r['bit'] and 2 * a - b == r['rise']
                assert r['words'] in (15, 16)
                assert r['received'] == [0x55, 0xaa, 0, 255] and r['bad_stop'] == [0xa5, 1]
            print('trained: 50/50 clean, 200 data bytes, 50 bad stops and 50 recoveries')
            continue
        assert all(len(r['received']) == 1 and r['irq'] in (0, 1) for r in rows)
        errors = sum(r['irq'] for r in rows)
        silent = sum(r['received'] != [0x55] and not r['irq'] for r in rows)
        print(f'{mode}: {50-errors-silent}/50 clean, {errors} framing, {silent} silent errors')
        if mode == 'rate':
            assert all(r['received'] == ([0] if r['rise'] == 28 else [0x55])
                       and r['irq'] == int(r['rise'] == 28) for r in rows)
        else:
            assert (errors, silent) == (13, 7)
            assert all(r['received'] == [0x55] and not r['irq'] for r in rows
                       if r['bit'] == 40 and r['rise'] <= 10)

    ps2 = read('ps2')
    assert ps2['cuts'] == [1, 5, 10] and ps2['probe'] == 0x1c
    assert [r[:3] for r in ps2['cases']] == [[1500,1500,0], [1500,2300,200], [2200,1800,300]]
    for raw, byte, odd in [(r[3], 0x5a, 1) for r in ps2['cases']] + [(ps2['bad_parity_raw'], 0x43, 0)]:
        assert (raw & 0x803f) == 0x8000 and (raw >> 6 & 255) == byte
        assert (raw >> 6 & 511).bit_count() % 2 == odd
    print('PS/2: 3 duty profiles, parity corruption visible, 3 timeout recoveries')

    rows = read('i2c')
    assert len(rows) == 40
    for i, profile in enumerate([(0,0,75,50), (5,15,75,50), (15,5,85,40),
                                 (15,15,75,50), (40,40,240,260)]):
        for j, r in enumerate(rows[8*i:8*i+8]):
            assert tuple(r[k] for k in ('sda','scl','low','high')) == profile
            assert r['addr'] == (0x53 if j == 0 else 0x52) and r['ack'] == int(j > 0)
            assert r['bits'] == (0,8,1,8,3,8,6,8)[j]
            assert r['data'] == (0,0x55,0xaa,0x69,0xaa,0x69,0xaa,0x69)[j]
            assert r['words'] == ([r['data']] if j % 2 else [])
    print('I2C: 40/40, 5 wrong addresses, 15 partial writes, 20 valid writes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'docs/evidence/wire-stress')
    check(parser.parse_args().directory)
