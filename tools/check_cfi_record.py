"""Check the recorded Sycamore identification window and observed stretch positions."""
import json
from pathlib import Path
import subprocess
import sys


def check(path):
    # Keep the original board-session checker and its input manifest unchanged.
    original = Path(__file__).resolve().parents[1] / 'fpga/cfi/check.py'
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if bytes(rows[3]['value'][16:19]) != b'QRY':
        raise ValueError('missing CFI QRY signature')
    observed = 0
    for row in rows[1:]:
        selectors = row['selectors']
        offset = selectors[-1] if selectors else 255
        first = 9 * (2 + len(selectors) if selectors else 1)
        valid = min(len(row['value']), max(0, 32 - offset))
        previous = -1
        for position, duration in row['stretches']:
            if (position not in range(first, first + 9 * valid, 9)
                    or position <= previous or duration <= 0):
                raise ValueError('invalid CFI clock stretch')
            previous = position
            observed += 1
    # Short holds may finish before the Pi samples SCL.
    if not observed:
        raise ValueError('no CFI clock stretches observed')
    subprocess.run([sys.executable, str(original), str(path)], check=True)


if __name__ == '__main__':
    check(Path(sys.argv[1]))
