"""pex_fifo against a deque: random push/push2/pop, flush, level/full/empty/dout every cycle.

push2 (the host port) lands behind push in the same edge if there is room once that edge's
pop and push are counted (spec_questions Q22)."""
from collections import deque

import cocotb

from common import cycle, rng_for, settle, start


@cocotb.test()
async def fifo_random(dut):
    rng = rng_for(dut)
    depth = int(dut.DEPTH.value)
    model = deque()
    dut.push.value = 0
    dut.pop.value = 0
    dut.flush.value = 0
    dut.din.value = 0
    dut.push2.value = 0
    dut.din2.value = 0
    await start(dut)
    hits = {"full": 0, "empty": 0, "both_when_full": 0, "two_pushes": 0, "push2_on_pop_when_full": 0}
    for n in range(4000):
        await cycle(dut)
        push = rng.random() < 0.55
        pop = rng.random() < 0.45
        flush = rng.random() < 0.01
        din = rng.randrange(1 << 16)
        push2 = rng.random() < 0.3
        din2 = rng.randrange(1 << 16)
        dut.push.value, dut.pop.value, dut.flush.value, dut.din.value = push, pop, flush, din
        dut.push2.value, dut.din2.value = push2, din2
        await settle()
        assert int(dut.level.value) == len(model), n
        assert bool(dut.full.value) == (len(model) == depth), n
        assert bool(dut.empty.value) == (len(model) == 0), n
        if model:
            assert int(dut.dout.value) == model[0], n
        hits["full"] += len(model) == depth
        hits["empty"] += len(model) == 0
        hits["both_when_full"] += push and pop and len(model) == depth
        hits["push2_on_pop_when_full"] += push2 and pop and len(model) == depth
        if flush:
            model.clear()
            continue
        was_full, was_empty = len(model) == depth, len(model) == 0
        if pop and not was_empty:
            model.popleft()
        if push and not was_full:
            model.append(din)
            hits["two_pushes"] += push2 and len(model) < depth
        if push2 and len(model) < depth:
            model.append(din2)
    dut._log.info(f"coverage {hits}")
    assert all(hits.values()), hits
