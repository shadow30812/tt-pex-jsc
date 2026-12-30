"""Compare H1 against the pinned M6 functional netlist after contracting 44 buffers."""
import hashlib
from pathlib import Path
import re
import sys
from zipfile import ZipFile

BASE = 'cb1cc08f6e3eea19776fefc9f4e8cac2dcb7cbbaf07eac174b615df17ef40897'
INSTANCE = re.compile(r'^ (\w+) (\S+) +\((.*?)\);', re.S | re.M)
PORT = re.compile(r'\.(\w+)\(([^)]*)\)')


def read(path):
    if path.suffix == '.zip':
        with ZipFile(path) as z:
            return z.read('tt_submission/tt_um_shadow30812_pex.v')
    return path.read_bytes()


def cells(netlist):
    result = {}
    for kind, name, args in INSTANCE.findall(netlist.decode()):
        # Filler and decap cells have no logical ports. Diodes are
        # checked separately in the physical antenna and load reports.
        if not args and re.fullmatch(r'sg13cmos5l_(?:fill|decap)_\d+', kind):
            continue
        if kind == 'sg13cmos5l_antennanp' and name.startswith('ANTENNA_'):
            continue
        if name in result:
            raise ValueError(f'duplicate instance {name}')
        ports = dict(PORT.findall(args))
        if not ports or PORT.sub('', args).strip(' ,\n\t').replace(',', '').strip():
            raise ValueError(f'unexpected port syntax on {name}')
        result[name] = kind, ports
    if sum(k.startswith('RM_IHPSG13_') for k, _ in result.values()) != 2:
        raise ValueError('expected both SRAMs')
    if len(result) < 20000:
        raise ValueError('incomplete PEX netlist')
    return result


def compare(before, after):
    if hashlib.sha256(before).hexdigest() != BASE:
        raise ValueError('expected the M6 netlist')
    old, new = cells(before), cells(after)
    targets = Path(__file__).resolve().parents[2].joinpath('pad_readback.tcl').read_text()
    pins = re.findall(r'^    (_\d+_) \{(\S+)\}$', targets.split('set h1_targets {')[1].split('\n}')[0], re.M)
    if len(dict(pins)) != 44:
        raise ValueError('missing H1 targets')
    for reg, net in pins:
        buf = 'pex_h1'+reg
        kind, ports = new.pop(buf)
        if kind != 'sg13cmos5l_buf_2' or ports != {'A': net, 'X': buf+'n'}:
            raise ValueError(f'wrong buffer on {reg}: {kind}, {ports}')
        if old[reg][1]['D'] != net or new[reg][1]['D'] != buf+'n':
            raise ValueError(f'wrong capture pin {reg}')
        new[reg][1]['D'] = net
    changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
    if changed:
        raise ValueError(f'{len(changed)} other instance differences: {changed[:8]}')
    print(f'44 noninverting capture buffers verified, {len(old)} original cell maps match')


if __name__ == '__main__':
    compare(*(read(Path(path)) for path in sys.argv[1:]))
