"""Derive loader transactions from the same ROM as the earlier I2C trial."""
import json
import random
from pathlib import Path

here = Path(__file__).resolve().parent
frames, frame = [], []
for word in (here.parent / 'boot.hex').read_text().splitlines()[:172]:
    value = int(word, 16)
    frame.append(value & 255)
    if value & 256:
        frames.append(bytes(frame).hex())
        frame = []
assert not frame and frames[-4] == '40500052' and frames[-1] == '40100012'
seed = 0x50455819
rng = random.Random(seed)
addresses = rng.sample(range(8, 120), 8)
cases = []
for addr in addresses:
    sizes = rng.sample(range(1, 5), 4)
    for i, n in enumerate(sizes):
        miss = rng.choice([v for v in range(8, 120) if v != addr])
        cases.append(dict(addr=addr, miss=2*miss + i%2, split=i>=2,
                          data=bytes(rng.randrange(256) for _ in range(n)).hex()))
print(json.dumps(dict(seed=seed, frames=frames, cases=cases), indent=2))
