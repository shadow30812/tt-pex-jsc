"""Generate post-trial optimized images, certificates and negative controls."""
from binascii import crc_hqx
from copy import deepcopy
from hashlib import sha256
import argparse
import json
from pathlib import Path

import pexasm
from partition.search import optimize
from certificate import verify
from compare import CASES, simulate
from check import need


def controls(contract,proof,record):
    for key in ('peak','empty_waits','bound_cycles','trace','setup','words'):
        bad = dict(proof)
        bad[key] = None
        if key == 'setup':
            bad[key] = dict(proof[key],host=True)
        reject(contract,bad)
    reject(dict(contract,deadline=proof['bound_cycles']-1),proof)
    reject(contract,proof,dict(record,management=[11]))
    reject(contract,proof,dict(record,samples=[2]))
    for im,image in enumerate(proof['images']):
        if not image:
            continue
        for i in range(len(image['words'])):
            bad = deepcopy(proof)
            # Change each opcode, including WAIT, loop backedges and HALT.
            bad['images'][im]['words'][i] ^= 0x1000
            reject(contract,bad)


def reject(*args):
    try:
        verify(*args)
    except ValueError:
        return
    raise ValueError('accepted mutated certificate')


def emit(root, custom=None):
    root.mkdir()
    contracts,rows = {},[]
    cases = [(f'n{n}-{d}',sha256(f'PEX Jan1 placement {n}'.encode()).digest()[:n],d,False)
             for n,d in CASES]
    cases += [('repeat',b'PEX'*16,1900,False),('constant',b'\x81'*32,1200,False),
              ('crc',bytes(range(48)),1800,True),('odd',b'abcdefg',300,False),
              ('tight',bytes(range(16)),560,False),('one',b'X',45,False)]
    if custom is not None:
        cases = [('user',bytes.fromhex(custom.hex),custom.deadline,custom.crc)]
    for name,data,deadline,crc in cases:
        row = dict(name=name,deadline=deadline)
        rows.append(row)
        try:
            sources,plan = optimize(data,deadline,checksum=crc,
                                    objective=custom.objective if custom else 'engines')
        except ValueError as exc:
            if name != 'n8-240':
                raise
            row['refused'] = str(exc)
            continue
        contract = dict(hex=data.hex(),deadline=deadline,crc=crc)
        contracts[name] = contract
        payload = data+(crc_hqx(data,65535).to_bytes(2,'big') if crc else b'')
        programs = [pexasm.assemble(s) if s else None for s in sources]
        images = [dict(config=p.config,words=p.words) if p else None for p in programs]
        result = simulate(programs,payload)
        samples = result.pop('samples')
        t = result['elapsed']
        proof = {k:plan[k] for k in ('words','peak','empty_waits','bound_cycles')}
        proof.update(images=images, trace=sha256(bytes(samples[:t+1])).hexdigest(),
                     setup=dict(clock_hz=50000000,dividers=[1,1],owners=[3,3,3],
                                empty=True,host=False,trigger=8))
        record = dict(samples=samples,images=images,elapsed=t,management=[])
        verify(contract,proof,record)
        controls(contract,proof,record)
        for e,source in enumerate(sources):
            if source:
                (root/f'{name}-{e}.pex').write_text(source)
        row.update(result,plan=plan,within=True,payload=payload.hex())
        print(name,plan['packing'],plan['words'],t,len(plan['frontier']))
        (root/(name+'.cert')).write_text(json.dumps(proof)+'\n')
        (root/(name+'.json')).write_text(json.dumps(record)+'\n')
    (root/'contracts.json').write_text(json.dumps(contracts,indent=2)+'\n')
    (root/'summary.json').write_text(json.dumps(rows,indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--hex',help='compile this fixed payload instead of the suite')
    parser.add_argument('--deadline',type=int,default=2000)
    parser.add_argument('--crc',action='store_true')
    parser.add_argument('--objective',choices=['engines','cycles','max_words','total_words','peak'],
                        default='engines')
    args = parser.parse_args()
    try:
        emit(args.output,args if args.hex is not None else None)
    except ValueError as exc:
        parser.error(str(exc))
