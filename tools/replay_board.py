"""Replay recorded FPGA experiments locally with no hardware or third-party modules."""
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]


def replay(folder, record):
    directory = root / 'fpga' / folder
    subprocess.run([sys.executable, str(directory/'check.py'), str(directory/record)],
                   check=True, cwd=root)


def main():
    path = 'evidence/trial2/results.jsonl'
    rows = [json.loads(line) for line in (root/'fpga/live'/path).read_text().splitlines()]
    print('Recorded firmware changes on one physical FPGA image', flush=True)
    for row in rows:
        if row['case'] == 'load':
            print(f"{row['utc']}  {row['program']:20} {row['words']:2} words", flush=True)
    replay('live', path)
    replay('spi', 'evidence/results.jsonl')
    replay('arty', 'evidence/results.jsonl')
    subprocess.run([sys.executable, str(root/'tools/check_cfi_record.py'),
                    str(root/'fpga/cfi/evidence/results.jsonl')], check=True, cwd=root)
    replay('gateway', 'evidence/results.jsonl')
    replay('i2c', 'evidence/results.jsonl')
    for session in ('attempt3', 'repeat'):
        replay('i2c/random', f'evidence/{session}/results.jsonl')


if __name__ == '__main__':
    main()
