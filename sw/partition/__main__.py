import argparse
import json
from pathlib import Path
import pexasm
from . import compile_pair

parser = argparse.ArgumentParser(description='Compile one bounded PEX transaction')
parser.add_argument('spec', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
try:
    sources, report = compile_pair(json.loads(args.spec.read_text()))
except ValueError as exc:
    parser.error(str(exc))
args.output.mkdir(parents=True, exist_ok=False)
for e, src in enumerate(sources):
    program = pexasm.assemble(src)
    (args.output / f'e{e}.pex').write_text(src)
    (args.output / f'e{e}.json').write_text(json.dumps(dict(words=program.words,
        config=dict(program.config, CLKDIV_INT=report['dividers'][e])), indent=2)+'\n')
(args.output / 'report.json').write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps(report))
