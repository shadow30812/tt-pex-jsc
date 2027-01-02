"""One continuous model session, no reset between transactions."""
from pathlib import Path
import json
import sys

from helpers import install, owner
from pexasm import assemble
from pexsim import Chip, regs as R
from peer import Peer

CASES = [
    (0x00, [('ok', 0xff)]),
    (0xaf, [('bad', 0x59), ('ok', 0xa6)]),
    (0x58, [('silent', 0), ('ok', 0x81)]),
    (0x81, [('bad', 0x00), ('silent', 0)]),
    (0xff, [('silent', 0), ('bad', 0xff)]),
    (0x12, [('silent', 0), ('silent', 0)]),
    (0x5d, [('bad', 0x35), ('bad', 0x10)]),
    (0x80, [('ok', 0x00)]),
]


def expected(attempts):
    kind, data = attempts[-1]
    return (len(attempts)-1)*1024 + dict(ok=data, silent=256, bad=512)[kind]


def images(folder):
    return [assemble((Path(folder)/f'e{i}.pex').read_text()) for i in (0, 1)]


def pulse(t):
    # Three unequal, well-separated active windows per 641 ticks.
    a = t % 641
    return int(32 <= a < 80 or 210 <= a < 290 or 439 <= a < 496)


def run(folder, cases=CASES):
    fw = images(folder)
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    for i, image in enumerate(fw):
        install(chip, i, image)
    for pin in range(13,17):
        owner(chip, pin, 2 + (pin == 16))
    peer = Peer(None, [])
    t = 0
    records = []
    for q, attempts in cases:
        start = t
        result = None
        changes = []
        last = None
        while True:
            dt = t - start
            if dt == 16:
                chip.write_reg(R.eng(0,'TXFIFO'), q)
                peer.accept(t, q, attempts)
            pads = chip.pins.uo_out >> 2
            p = pulse(t)
            inputs = peer.step(t, pads, p) | p << 2
            if (pads, inputs) != last:
                changes.append([dt, pads, inputs])
                last = pads, inputs
            assert chip.pins.uio_oe == 0 and pads < 16, 'pin ownership'
            if result is None and chip.engines[0].rx.q:
                assert peer.done, 'premature completion'
                assert list(chip.engines[0].rx.q) == [expected(attempts)], 'record'
                result = t
            assert dt < 16 or not peer.done or result is not None or t-peer.end < 2048, 'missing record'
            assert dt < 120000, 'watchdog'
            if result is not None and t >= result+256 and not p and not (pads & 8):
                assert len(chip.engines[0].rx.q) == 1, 'duplicate'
                assert chip.read_reg(R.eng(0,'RXFIFO')) == expected(attempts), 'drain'
                peer.finish()
                records.append(dict(q=q, attempts=attempts, changes=changes,
                                    completion=result-start, word=expected(attempts)))
                break
            chip.step(2, inputs << 2)
            assert not any(e.trapped or e.halted for e in chip.engines), 'engine stopped'
            t += 1
        chip.step(2, inputs << 2)
        t += 1
    return records


if __name__ == '__main__':
    data = run(sys.argv[1])
    print('words', [len(i.words) for i in images(sys.argv[1])])
    print('completion clocks', [r['completion']-16 for r in data])
    if len(sys.argv)>2:
        Path(sys.argv[2]).write_text(json.dumps(data, separators=(',', ':'))+'\n')
