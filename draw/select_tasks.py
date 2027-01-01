"""Reproduce with python3 draw/select_tasks.py draw/round.json."""
import hashlib
import json
import sys

ROUND = 6780391
PAIRS = [
    ('74HC595', 'CD4094'), ('MCP4921','DAC7512'),
    ('WS2801','LPD8806'), ('JVC-IR','Samsung32-IR'),
    ('EV1527','HT12E'), ('servo-PWM','PPM-sum'),
    ('SNES','PSX-pad'), ('74HC165','CD4021'),
    ('ADC0832','MCP3201'), ('MAX31855','ADS7883'),
    ('8080-write','6800-write'), ('Centronics','four-phase-return-to-zero')
]


def draw(record):
    sig = bytes.fromhex(record['signature'])
    seed = hashlib.sha256(sig).digest()
    if record['round'] != ROUND or seed.hex() != record['randomness'] or len(sig) != 96:
        raise ValueError('wrong drand mainnet round or inconsistent digest')
    return [pair[seed[i] & 1] for i, pair in enumerate(PAIRS)]


if __name__ == '__main__':
    print(*draw(json.load(open(sys.argv[1]))), sep='\n')
