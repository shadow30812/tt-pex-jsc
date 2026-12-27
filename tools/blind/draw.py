"""Map a quicknet round to one transaction per pair, in published order."""
import hashlib
import json
from pathlib import Path
import sys

ROUND = 35183732
PAIRS = (("tlc5620", "rgb_led_spi"), ("avr_isp", "adns5020"), ("cc1101", "nrf24l01"))


def draw(record):
    signature = bytes.fromhex(record["signature"])
    if record["round"] != ROUND or len(signature) != 48:
        raise ValueError("wrong round or signature length")
    digest = hashlib.sha256(signature).digest()
    if record.get("randomness", digest.hex()) != digest.hex():
        raise ValueError("inconsistent randomness")
    return digest.hex(), [pair[byte & 1] for byte, pair in zip(digest, PAIRS)]


if __name__ == "__main__":
    print(*draw(json.loads(Path(sys.argv[1]).read_text())), sep="\n")
