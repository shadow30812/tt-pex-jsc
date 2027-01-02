"""Exhaust every single-bit substitution at the compiler/checker boundary."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from certify import certify, read


def campaign(root):
    counts = []
    for i in range(1, 6):
        src = Path(__file__).resolve().parent / 'trial' / f'{i:02}.json'
        spec = read(src)
        folder = root / str(i)
        subprocess.run([sys.executable, '-m', 'partition', str(src), str(folder)],
                       check=True, stdout=subprocess.DEVNULL)
        report = certify(folder, spec)
        count = 0
        for engine in (0, 1):
            file = folder / f'e{engine}.json'
            obj = read(file)
            original = file.read_bytes()
            for field in ('words', 'config'):
                data = obj[field]
                keys = range(len(data)) if field == 'words' else data.keys()
                for key in keys:
                    for bit in range(16):
                        data[key] ^= 1 << bit
                        file.write_text(json.dumps(obj))
                        data[key] ^= 1 << bit
                        try:
                            certify(folder, spec)
                        except ValueError:
                            count += 1
                        else:
                            raise RuntimeError((src.name, engine, field, key, bit))
            file.write_bytes(original)
            if certify(folder, spec) != report:
                raise RuntimeError('positive control failed after restoration')
        counts.append(count)
        print(src.name, count, 'rejected')
    print(sum(counts), 'single-bit substitutions rejected')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        campaign(Path(directory))
