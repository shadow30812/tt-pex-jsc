"""Two pulse responders on E0. Run with PYTHONPATH=sw:sw/tests."""
from itertools import product

from helpers import install, owner
from pexasm import assemble
from pexsim import Chip


def program():
    code = ["nop side 0"] * 57

    def emit(pc, *block):
        assert all(w == "nop side 0" for w in code[pc:pc+len(block)])
        code[pc:pc+len(block)] = block

    emit(0, "mov pc, pins side 0")
    # A arrives first. Start A at tick 1 and check B at ticks 2, 4, 6.
    emit(4, "jmp check_b side 1")
    # B arrives first. Start B at tick 2 and check A at ticks 2, 4, 6.
    emit(8, "set x, 2 side 0", "check_a: mov pc, ~pins side 2")
    # Simultaneous.
    emit(12, "nop side 3 [3]", "nop side 3 [1]", "mov pc, pins side 0")
    emit(15, "check_b: jmp pin, b3 side 1", "nop side 1",
         "jmp pin, b5 side 1", "nop side 1",
         "jmp pin, b7 side 1", "mov pc, pins side 0")
    # B starts at 3, 5 or 7. Drop A at tick 7 in all three cases.
    emit(21, "b3: nop side 3 [3]", "nop side 2 [1]", "mov pc, pins side 0",
         "b5: nop side 3 [1]", "nop side 2 [3]", "mov pc, pins side 0",
         "b7: nop side 2 [3]", "nop side 2 [1]", "mov pc, pins side 0")
    # A starts at 3 or 5. X is now 1 or 0. Drop B at tick 8.
    emit(30, "early: jmp x--, a3 side 3",
         "nop side 3", "nop side 1 [2]", "mov pc, pins side 0",
         "a3: nop side 3 [2]", "nop side 1", "mov pc, pins side 0")
    # ~12 & 63 = 51. At tick 7, fall through and finish A alone.
    emit(51, "jmp x--, early side 3", "nop side 1 [3]",
         "nop side 1", "mov pc, pins side 0")
    # ~8 & 63 = 55. After tick 7 resume normal polling.
    emit(55, "jmp x--, check_a side 2", "mov pc, pins side 0")
    return assemble(""".program overlap
.side_set 2
.config in_base=0 ss_base=13 jmp_pin=3
""" + "\n".join(code))


def run(image, starts, length):
    chip = Chip(has_codec=[False, True], has_crc=[True, False])
    install(chip, 0, image)
    for p in (13, 14):
        owner(chip, p, 2)
    trace = []
    for t in range(length):
        raw = sum(4 << i for i, lane in enumerate(starts)
                  if any(s <= t < s + 7 for s in lane))
        trace.append(chip.step(uio_in=raw)["uo_out"] >> 2)
    return trace


def check(trace, starts):
    assert all(0 <= v < 4 for v in trace)
    latencies = []
    for i, lane in enumerate(starts):
        bits = [v >> i & 1 for v in trace]
        assert bits[-1] == 0
        rises = [t for t, v in enumerate(bits) if v and not bits[t-1]]
        assert len(rises) == len(lane), (starts, i, rises)
        for s, t in zip(lane, rises):
            assert 5 <= t-s <= 6, (starts, i, s, t)
            assert bits[t:t+7] == [1]*6 + [0], (starts, i, s, t)
            latencies.append(t-s)
    return latencies


def predict(d):
    """Expected G13–G18 from the draw schedule, independent of assembly."""
    a = 6 if -7 <= d < 0 and d % 2 else 5
    b = 5 if 0 <= d <= 6 and d % 2 == 0 else 6
    return [int(24+a <= t < 30+a or 69 <= t < 75)
            + 2*int(24+d+b <= t < 30+d+b or 86 <= t < 92)
            for t in range(100)]


def serial_score(resume, latency):
    """One idle poll per tick, fixed service time, no polls during service."""
    total = 0
    for d in range(-10, 11):
        for start in (0, d):
            sample = start if start == min(0, d) else max(start, min(0, d)+resume)
            total += sample < start+7 and sample+latency <= start+6
    return total


def main():
    # Resume >= 12 is equivalent to 12 for the initial-pair deadline.
    scores = {(r, l): serial_score(r, l) for r in range(7, 13) for l in (5, 6)}
    assert scores[9, 5] == 28 and max(scores.values()) == scores[7, 5] == 32
    print("serial family best:", max(scores.values()), "/42 initial")
    image = program()
    print(len(image.words), "words including padding")
    latencies = []
    for d in range(-10, 11):
        starts = ([24, 64], [24+d, 80])
        trace = run(image, starts, 100)
        assert trace == predict(d), d
        latencies.extend(check(trace, starts))
    print("draw: 42 initial + 42 recovery,", latencies.count(5), "at 5 clocks,",
          latencies.count(6), "at 6 clocks")

    # At most two starts fit on one lane within 18 ticks at spacing >= 13.
    lanes = [()] + [(s,) for s in range(18)]
    lanes += [(s, t) for s in range(18) for t in range(s+13, 18)]
    count = sum(len(check(run(image, starts, 36), starts))
                for starts in product(lanes, repeat=2))
    assert len(lanes) == 34 and count == 3264
    print(len(lanes)**2, "bounded schedules,", count, "requests passed")

    # G3 repeats after 12 clocks. E0 is occupied until sample 13.
    starts = ([6], [0, 12])
    trace = run(image, starts, 36)
    rises = [t for t, v in enumerate(trace) if v & 2 and not trace[t-1] & 2]
    assert rises == [6, 19], rises
    print("spacing 12 negative control: second G3 latency", rises[1]-12)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    main()
