"""Negative controls for saved board samples and decoded MOSI annotations."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from bench.sigrok_check import check

ROOT = Path(__file__).resolve().parents[2]


def test_spi_exact_bytes():
    data = 'spi-1: A5\nspi-1: 3C\nspi-1: 00\nspi-1: FF\nspi-1: 81\n'
    check('spi', data)
    with pytest.raises(ValueError):
        check('spi', data.replace('spi-1: 3C', 'spi-1: DE\nspi-1: 3C'))


def test_recorded_cfi(tmp_path):
    source = ROOT / 'fpga/cfi/evidence/results.jsonl'
    command = [sys.executable, str(ROOT / 'tools/check_cfi_record.py')]
    subprocess.run([*command, source], check=True)
    for fault in ('signature', 'no holds', 'misplaced hold'):
        rows = [json.loads(line) for line in source.read_text().splitlines()]
        for row in rows[1:]:
            if fault == 'no holds':
                row['stretches'] = []
            elif fault == 'misplaced hold':
                row['stretches'] = [[1, 100]]
            else:
                offset = row['selectors'][-1] if row['selectors'] else 255
                for i in range(len(row['value'])):
                    if offset + i == 16:
                        row['value'][i] = 0
                        bits = row['samples']
                        start = len(bits) - 9 * (len(row['value']) - i)
                        row['samples'] = bits[:start] + '00000000' + bits[start+8:]
        bad = tmp_path / 'bad.jsonl'
        bad.write_text(''.join(json.dumps(row) + '\n' for row in rows))
        if fault == 'signature':
            subprocess.run([sys.executable, ROOT / 'fpga/cfi/check.py', bad], check=True)
        result = subprocess.run([*command, bad], capture_output=True, text=True)
        assert result.returncode != 0 and 'ValueError:' in result.stderr
