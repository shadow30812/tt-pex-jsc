"""Build a participant zip without the grader, prior firmware or project history."""
from pathlib import Path
import argparse
import zipfile

root = Path(__file__).resolve().parents[2]
files = {"TASK.md": root / "tools/human/TASK.md", "isa.md": root / "docs/isa.md",
         "LICENSE": root / "LICENSE"}
for source in sorted((root / "sw/pexasm").glob("*.py")):
    files["pexasm/" + source.name] = source
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
parser.add_argument('--guided', action='store_true', help='include a pin lesson and orientation')
args = parser.parse_args()
if args.guided:
    files['START-HERE.md'] = root / 'tools/human/START-HERE.md'
    files['first-pin.md'] = root / 'docs/first-pin.md'
    files['SYNTAX.md'] = root / 'tools/human/SYNTAX.md'
    files['lamp.pex'] = root / 'tools/human/lamp.pex'
with zipfile.ZipFile(args.output, "w") as packet:
    for name, source in files.items():
        info = zipfile.ZipInfo("pex-task/" + name)
        packet.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
