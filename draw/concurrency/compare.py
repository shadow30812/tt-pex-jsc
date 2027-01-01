"""Run with PYTHONPATH=sw:sw/tests python draw/concurrency/compare.py."""
from collections import Counter
from helpers import install, owner
from pexasm import assemble
from pexsim import Chip


def dedicated(i):
    return assemble(f"""
.program lane{i}
.config set_base={13+i} set_count=1
.wrap_target
    wait 1 gpio {2+i}
    set pins, 1 [5]
    set pins, 0
    wait 0 gpio {2+i}
.wrap
""")


# G2,G3 form PC bits 2,3. Sample both every idle cycle, including
# simultaneous starts. The active handler outlasts a seven-cycle input.
shared = assemble("""
.program dispatch
.config in_base=0 set_base=13 set_count=2
poll: mov pc, pins
    nop
    nop
    nop
    set pins, 1 [5]
    set pins, 0
    jmp poll
    nop
    set pins, 2 [5]
    set pins, 0
    jmp poll
    nop
    set pins, 3 [5]
    set pins, 0
    jmp poll
""")


def simulate(dual, starts):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    for i in range(2):
        if dual or not i:
            install(chip, i, dedicated(i) if dual else shared)
        owner(chip, 13+i, 2+i if dual else 2)
    trace = []
    for t in range(100):
        raw = sum(4 << i for i, lane in enumerate(starts)
                  if any(s <= t < s+7 for s in lane))
        trace.append(chip.step(uio_in=raw)["uo_out"] >> 2)
    assert trace[-1] == 0
    return trace


def score(trace, starts):
    result = Counter()
    for i, lane in enumerate(starts):
        bits = [v >> i & 1 for v in trace]
        pulses = [t for t, v in enumerate(bits) if v and not bits[t-1]]
        for t in pulses:
            assert bits[t:t+7] == [1]*6 + [0]
        for s in lane:
            hits = [t for t in pulses if s <= t < s+20]
            assert len(hits) <= 1
            if hits:
                pulses.remove(hits[0])
                result[hits[0]-s] += 1
            else:
                result["lost"] += 1
        assert not pulses
    return result


def sweep(dual, offsets):
    total = Counter()
    for d in offsets:
        starts = ([24, 64], [24+d, 80])
        trace = simulate(dual, starts)
        result = score(trace, starts)
        # Both isolated follow-up requests must succeed after each collision.
        assert trace[69:75] == [1]*6 and trace[85:91] == [2]*6
        total.update(result)
    return total


if __name__ == "__main__":
    for dual in (False, True):
        control = sweep(dual, [-12, 0, 12])
        assert control == {5: 12}
        result = sweep(dual, range(-10, 11))
        print("dual" if dual else "single", result, "on time", result[5]+result[6])
        if dual:
            assert result == {5: 84}
        else:
            assert result == {5: 68, **dict.fromkeys(range(6, 12), 2), "lost": 4}
