"""Replay the blind answer and an engineering variation, plus crossed controls."""
import json
import sys
from pathlib import Path

import score
from variant import replay, Little
from peer import Peer

root = Path(__file__).resolve().parents[1]


def serial(changes):
    # Strip the independently scheduled echo and align at FRAME assertion.
    edges = []
    last = 0, 0
    for t, pads, inputs in changes:
        pair = pads & 7, inputs & 3
        if pair != last:
            if not edges:
                assert pads & 1
                start = t
            edges.append([t-start, *pair])
            last = pair
    return edges


def echo_latency(changes):
    prev = 0
    rises = [[], []]
    for t, pads, inputs in changes:
        state = ((pads >> 3) & 1) * 2 + ((inputs >> 2) & 1)
        for bit in (0, 1):
            if state & ~prev & (1 << bit):
                rises[bit].append(t)
        prev = state
    delays = [b-a for a,b in zip(*rises, strict=True)]
    assert delays and set(delays)=={5}
    return len(delays)


def verify(order, folder, run, peer_type):
    model = run(root/folder)
    directory = root/'records'
    assert json.loads(json.dumps(model)) == json.loads((directory/f'{order}.json').read_text())
    hdl = json.loads((directory/f'{order}-hdl.json').read_text())
    changes = iter(hdl['changes'])
    nxt = next(changes, None)
    peer = peer_type(None, [])
    pads = inputs = 0
    t = 0
    for i, (row, rec) in enumerate(zip(model, hdl['records'], strict=True)):
        start, end, word = rec
        assert row['word']==word
        while t <= end:
            if t == start:
                peer.accept(t, *score.CASES[i])
            if nxt and nxt[0]==t:
                _, pads, inputs = nxt
                nxt = next(changes, None)
            p = score.pulse(t)
            assert peer.step(t, pads, p) | p << 2 == inputs
            t += 1
        assert peer.done and peer.end==end
        edges = [r for r in hdl['changes'] if start<=r[0]<=end]
        assert serial(edges)==serial(row['changes']), (order,i)
    while nxt:
        if t == nxt[0]:
            _, pads, inputs = nxt
            nxt = next(changes, None)
        p = score.pulse(t)
        assert peer.step(t,pads,p) | p << 2 == inputs
        t += 1
    peer.finish()
    assert model[1]['q']==0xaf
    af = echo_latency(model[1]['changes'])
    all_hdl = echo_latency(hdl['changes'])
    print(order, 'ECHO 5 clocks (100 ns) for', af, 'AF model pulses and',
          all_hdl, 'HDL pulses across the session')
    print(order, len(model), 'requests match, longest model completion',
          max(row['completion']-16 for row in model), 'clocks')


def sweep():
    # Permute all byte values, cycle the eight fault sequences, no chip reset.
    cases = []
    for q in range(256):
        attempts = [(kind, (q*73+19+7*j)%256 if kind!='silent' else 0)
                    for j,(kind,_) in enumerate(score.CASES[q%8][1])]
        cases.append((q,attempts))
    for run, folder in [(score.run, 'entries'), (replay, 'lsb')]:
        rows = run(root/folder, cases)
        print(folder, len(rows), 'extended model requests')


if __name__=='__main__':
    if not __debug__:
        sys.exit('Assertions required')
    verify('msb','entries',score.run,Peer)
    verify('lsb','lsb',replay,Little)
    for run, wrong in [(score.run, 'lsb'), (replay, 'entries')]:
        try:
            run(root/wrong, [(0x34, [('ok',0x96)])])
        except AssertionError as exc:
            assert str(exc)=='record'
        else:
            raise RuntimeError('wrong firmware returned correct byte')
    print('both crossed firmware controls detected')
    if '--sweep' in sys.argv:
        sweep()
