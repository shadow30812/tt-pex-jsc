"""Replay the frozen board transcript without FPGA access."""
from hashlib import sha256
import json
from pathlib import Path

from build import build
from check import check


def main():
    root = Path(__file__).resolve().parent
    for line in (root / 'inputs.sha256').read_text().splitlines():
        digest, name = line.split()
        if name == 'pex47.bit':
            # Private board image. Only its recorded digest is public.
            assert digest in (root / 'rules.md').read_text()
            continue
        path = root / name if name != 'run-board.sh' else root.parent / 'fpga/live' / name
        assert sha256(path.read_bytes()).hexdigest() == digest, name
    assert build() == json.loads((root / 'images.json').read_text())
    words = json.loads((root / 'cases.json').read_text())
    evidence = root / 'evidence'
    rows = [json.loads(line) for line in (evidence / 'results.jsonl').read_text().splitlines()]
    assert len(rows) == 24 and [row['word'] for row in rows] == words
    valid = words[1:16:2] + words[16:]
    assert sorted(valid) == [i * 16 + 15 - i for i in range(16)]
    for i in range(0, 16, 2):
        assert (words[i] ^ words[i+1]).bit_count() == 1
    latency = []
    for i, row in enumerate(rows):
        count = check(row)
        assert bool(count) == (row['word'] in valid)
        if i:
            start = row['requests'][0][0]
            assert start > rows[i-1]['end']
            assert start - rows[i-1]['requests'][-2][0] >= 250_000_000
        if count:
            latency.append((row['edges'][0][0] - row['requests'][-2][0]) / 1e6)
    restore = (evidence / 'restore.txt').read_text()
    assert '10ee:7021' in restore and 'RESTORED' in restore and restore.endswith('exit status 0\n')
    print(f'Tally Four 24/24, 16 replies, 8 silent then recovered, '
          f'first edge {min(latency):.3f} to {max(latency):.3f} ms')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    main()
