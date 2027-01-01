"""Check a fixed SPI certificate against a separately supplied contract."""
from binascii import crc_hqx
from hashlib import sha256
import json
from pathlib import Path
import sys

from check import check, need


def verify(contract, proof, capture=None):
    data = bytes.fromhex(contract['hex'])
    if contract['crc']:
        data += crc_hqx(data,65535).to_bytes(2,'big')
    need(proof['setup'] == dict(clock_hz=50000000, dividers=[1,1], owners=[3,3,3],
                                 empty=True, host=False, trigger=8), 'setup')
    images = proof['images']
    sizes = [len(im['words']) if im else 0 for im in images]
    need(proof['words'] == sizes, 'capacity')
    t,peak,waits,samples = check(images,data,owners=proof['setup']['owners'],
                                available=contract['deadline'])
    need(proof['peak'] == peak and proof['empty_waits'] == waits, 'FIFO')
    need(t+2 == proof['bound_cycles'] <= contract['deadline'], 'bound')
    need(sha256(bytes(samples)).hexdigest() == proof['trace'], 'trace')
    if capture is not None:
        need(capture['management'] == [], 'host activity')
        observed = capture['samples']
        need(capture['elapsed'] == t and len(observed) >= len(samples) and
             observed == samples+[samples[-1]]*(len(observed)-len(samples)), 'pads')
    return t


if __name__ == '__main__':
    root = Path(sys.argv[1])
    for name,spec in json.loads((root/'contracts.json').read_text()).items():
        proof = json.loads((root/(name+'.cert')).read_text())
        print(name,verify(spec,proof))
        for folder in sys.argv[2:]:
            verify(spec,proof,json.loads((Path(folder)/(name+'.json')).read_text()))
