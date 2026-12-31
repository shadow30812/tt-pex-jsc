"""Isolated Linux endpoint for PEX diagnostic frames. No IP or routing."""
import json, random, socket, time
from pathlib import Path

dev='eth-fpga'
assert {n for _,n in socket.if_nameindex()}=={dev,'lo'}
src=bytes.fromhex(Path('/sys/class/net/eth-fpga/address').read_text().strip().replace(':',''))
station=bytes.fromhex('020001000000')
rng=random.Random(20261231)
with socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x88b6)) as rx, socket.socket(socket.AF_PACKET,socket.SOCK_RAW,socket.htons(0x88b5)) as tx:
    rx.bind((dev,0x88b6))
    tx.bind((dev,0x88b5))
    for i in range(40):
        size=[60,65,128,256,512,1024,1514][i%7]
        kind={0:'address',4:'type'}.get(i%10,'valid')
        token=rng.randbytes(2)
        req=bytearray(station+src+bytes.fromhex('88b5')+token+rng.randbytes(size-16))
        if kind=='address': req[5]^=1
        if kind=='type': req[13]^=2
        time.sleep(0.04)
        tx.send(req)
        rx.settimeout(0.18)
        try: reply=rx.recv(2048)
        except socket.timeout: reply=b''
        print(json.dumps(dict(index=i,kind=kind,request=req.hex(),reply=reply.hex(),utc=time.time())),flush=True)
