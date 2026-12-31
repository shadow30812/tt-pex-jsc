"""Check every received byte, including return address and token."""
import sys,json
from pathlib import Path
rows=list(map(json.loads,Path(sys.argv[1]).read_text().splitlines()))
assert len(rows)==40
tokens=set()
for i,r in enumerate(rows):
    q=bytes.fromhex(r['request'])
    got=bytes.fromhex(r['reply'])
    assert r['index']==i and len(q)==[60,65,128,256,512,1024,1514][i%7]
    assert q[:6]==bytes.fromhex('020001000001' if i%10==0 else '020001000000')
    assert q[12:14]==bytes.fromhex('88b7' if i%10==4 else '88b5')
    expected=q[6:12]+q[:6]+bytes.fromhex('88b6')+q[14:16]+bytes(len(q)-16) if i%10 not in (0,4) else b''
    assert got==expected,(i,len(got),len(expected),got[:18].hex())
    tokens.add(q[14:16])
assert len(tokens)==40
print('32 diagnostic replies, 8 silent controls, 40 distinct tokens')
