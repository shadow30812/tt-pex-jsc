"""Recompute LIN parity and enhanced checksum, and check the raw Pi records."""
import json
import sys
from pathlib import Path

pid = 0x12
bits = [(pid >> i) & 1 for i in range(6)]
pid |= (bits[0] ^ bits[1] ^ bits[2] ^ bits[4]) << 6
pid |= (1 ^ bits[1] ^ bits[3] ^ bits[4] ^ bits[5]) << 7
total = pid + 0x34 + 0xab
checksum = 255 - ((total & 255) + (total >> 8))
frames = [('lin', 19200, bytes([0x55, pid, 0x34, 0xab, checksum])),
          ('dmx512', 250000, bytes([0, 18, 231]))]
rows = Path(sys.argv[1]).read_text().splitlines()
if len(rows) != 16:
    sys.exit(f'expected 16 records, found {len(rows)}')
errors = 0
for i, line in enumerate(rows):
    item = json.loads(line)
    name, baud, data = frames[i % 2]
    if (item['case'] != name or item['baud'] != baud or item['stray'] or
            bytes.fromhex(item['raw']) != b'\xff\x00\x00' + data):
        print(i, name, item['raw'], 'stray', item['stray'])
        errors += 1
print(f'{16-errors}/16 matching captures')
sys.exit(int(bool(errors)))
