"""Rebuild the two participant packets from public files, verifying every byte."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import hashlib
import sys

root = Path(__file__).resolve().parents[1]


def build(out):
    for label in ('pebble','reed'):
        packet = root/label/'packet'
        dest = out/label
        dest.mkdir(parents=True,exist_ok=False)
        for row in (packet/'SHA256SUMS').read_text().splitlines():
            digest, name = row.split()
            src = {'isa.md':root/'docs/isa.md', 'SYNTAX.md':root/'pebble/SYNTAX.md'}.get(name)
            if src is None:
                src = (root/'sw' if name.startswith('pexasm/') else packet)/name
            if hashlib.sha256(src.read_bytes()).hexdigest()!=digest:
                raise ValueError(src)
            (dest/name).parent.mkdir(exist_ok=True)
            copyfile(src, dest/name)
        copyfile(packet/'SHA256SUMS',dest/'SHA256SUMS')
        print(label, 'packet verified')


if __name__=='__main__':
    if len(sys.argv)==2:
        build(Path(sys.argv[1]))
    else:
        with TemporaryDirectory() as tmp:
            build(Path(tmp))
