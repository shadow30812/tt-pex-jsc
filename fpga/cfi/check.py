"""Decode recorded I2C bits, including final NACK and invalid reads."""
import sys, json, random
from pathlib import Path
rows = list(map(json.loads,Path(sys.argv[1]).read_text().splitlines()))
assert len(rows)==31 and rows[0]['samples']=='101001101' and not rows[0]['ack']
table=bytes(rows[3]['value'])
assert len(table)==32 and table[:3]==bytes.fromhex('010219'), table.hex()
rng=random.Random(525741)
cases=[([],1),([255],2),([0],32),([30],4),([32],1),([9,0],3)]
cases.extend(([rng.randrange(32)],rng.randint(1,6)) for _ in range(22))
cases.extend([([255],1),([0],3)])
valid=invalid=0
for i,(row,(sel,count)) in enumerate(zip(rows[1:],cases)):
    assert row['selectors']==sel and row['split']==bool(i%2)
    addr=sel[-1] if sel else 255
    data=table[addr:addr+count]
    valid+=len(data)
    invalid+=count-len(data)
    expected=data.ljust(count,b'\xff')
    seq=([164]+sel if sel else [])+[165]
    samples=''.join(f'{b:08b}0' for b in seq)+''.join(f'{b:08b}{int(j==count-1)}' for j,b in enumerate(expected))
    assert samples==row['samples'] and bytes(row['value'])==expected,(i,row['value'],expected.hex())
print('JEDEC/CFI',table.hex(),valid,'in-range bytes,',invalid,'error bytes')
