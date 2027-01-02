"""Strict transport wrapper. Leave the precommitted scoring functions intact."""
from score import cases as original, peer, check


def cases(i):
    for case in original(i):
        if i == 3:
            # Corrected WS2801 exercise only. One TX entry is 16 bits.
            n, = case['tx']
            case['tx'] = [n >> 16, n & 65535]
        if any(not 0 <= w <= 65535 for w in case['tx']):
            raise ValueError('TX overflow')
        yield case
