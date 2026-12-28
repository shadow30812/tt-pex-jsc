"""Compare G0 transitions while reporting the absolute first-edge offset."""
import json
import sys
from pathlib import Path


def compare(rtl, gate):
    for name in ("adb_command", "sirc", "dali", "rc5"):
        a, b = [json.loads((Path(root) / (name + ".json")).read_text())
                for root in (rtl, gate)]
        offset = b[0][0] - a[0][0]
        print(f"{name}: gate minus RTL first edge {offset} clocks")
        if abs(offset) > 1 or b != [[t + offset, v] for t, v in a]:
            raise ValueError(f"{name}: launch or waveform mismatch")


if __name__ == "__main__":
    compare(*sys.argv[1:])
