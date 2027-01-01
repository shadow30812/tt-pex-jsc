"""Verify both compiled images against the recorded gate/RTL pairs, or compare a rerun."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from grader.check import verify
from model import SPEC
from partition import compile_pair

here = Path(__file__).resolve().parent
archive = here/'traces.js'


def digest(b):
    return sha256(b).hexdigest()


def read_pair(folder, kind, gate=True):
    rtl = folder/f'{kind}-rtl'
    gates = folder/f'{kind}-gate' if gate else None
    verify(rtl, gates)
    return [json.loads((rtl/file).read_bytes()) for file in ('result.json','witness.json')]


def export(folder):
    captures = {kind: read_pair(folder, kind) for kind in ('fastest','slowest')}
    archive.write_text('const traces = '+json.dumps(captures,separators=(',',':'))+';\n')
    (here/'traces.sha256').write_text(digest(archive.read_bytes())+'  traces.js\n')


def main(args):
    packet = here/'packet'
    paths = {'isa.md': 'docs/isa.md', 'SYNTAX.md': 'tools/human/SYNTAX.md'}
    for line in (packet/'manifest.txt').read_text().splitlines():
        expected, name = line.split()
        if name.startswith('pexasm/'):
            file = here.parent/'sw'/name
        elif name in paths:
            file = here.parent/paths[name]
        else:
            file = packet/name
        if digest(file.read_bytes()) != expected:
            raise ValueError(f'frozen packet mismatch: {name}')
    if digest(archive.read_bytes()) != (here/'traces.sha256').read_text().split()[0]:
        raise ValueError('archive digest')
    pairs = json.loads(archive.read_text().removeprefix('const traces = ').rstrip(';\n'))
    for kind in ('fastest','slowest'):
        data, events = pairs[kind]
        sources, report = compile_pair(dict(json.loads(SPEC.read_text()), objective=kind))
        for name, source in zip(('TARGET','ANSWER'),sources):
            if digest(source.encode()) != data[name]['sha256']:
                raise ValueError('program changed')
        with tempfile.TemporaryDirectory() as tmp:
            for filename, value in [('result.json',data),('witness.json',events)]:
                (Path(tmp)/filename).write_text(json.dumps(value))
            print(kind, 'archived RTL witness, deduplicated RTL/gate trace')
            verify(Path(tmp))
        worst = max(events[3*i+2][0]-r['A'] for i,r in enumerate(data['rows']))
        if worst > report['bound_cycles']:
            raise ValueError('budget exceeded')
        if args and kind == args[1]:
            actual = read_pair(Path(args[0]),kind,args[2]=='gate')
            if actual != pairs[kind]:
                raise ValueError('replay differs from archive')
    try:
        compile_pair(dict(json.loads(SPEC.read_text()), deadline_cycles=394))
    except ValueError as exc:
        print('Negative control rejected:',exc)
    else:
        raise RuntimeError('strict deadline accepted')


if __name__ == '__main__':
    main(sys.argv[1:])
