"""Build a participant zip without the grader, prior firmware or project history."""
from pathlib import Path
import sys
import zipfile

root = Path(__file__).resolve().parents[2]
files = {"TASK.md": root / "tools/human/TASK.md", "isa.md": root / "docs/isa.md",
         "LICENSE": root / "LICENSE"}
for source in sorted((root / "sw/pexasm").glob("*.py")):
    files["pexasm/" + source.name] = source
with zipfile.ZipFile(sys.argv[1], "w") as packet:
    for name, source in files.items():
        info = zipfile.ZipInfo("pex-task/" + name)
        packet.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
