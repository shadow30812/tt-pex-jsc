"""Second PEX draw. See docs/diverse-draw.md for the committed rules."""
import hashlib
import json
from pathlib import Path
import sys

ROUND = 35197012
PAIRS = (("usb_power_delivery", "qi"), ("em4100", "ir_rc6"), ("sdcard_sd", "swim"))


def draw(record):
    signature = bytes.fromhex(record["signature"])
    if record["round"] != ROUND or len(signature) != 48:
        raise ValueError("wrong quicknet round or signature length")
    digest = hashlib.sha256(signature).digest()
    if record.get("randomness", digest.hex()) != digest.hex():
        raise ValueError("inconsistent digest")
    return digest.hex(), [pair[digest[i] & 1] for i, pair in enumerate(PAIRS)]


if __name__ == "__main__":
    print(*draw(json.loads(Path(sys.argv[1]).read_text())), sep="\n")
