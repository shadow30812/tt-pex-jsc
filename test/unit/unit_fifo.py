"""pex_fifo against a deque: random push/pop, flush, level/full/empty/dout every cycle."""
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
    await start(dut)
    hits = {"full": 0, "empty": 0, "both_when_full": 0}
    for n in range(4000):
        await cycle(dut)
        push = rng.random() < 0.55
        pop = rng.random() < 0.45
        flush = rng.random() < 0.01
        din = rng.randrange(1 << 16)
        dut.push.value, dut.pop.value, dut.flush.value, dut.din.value = push, pop, flush, din
        await settle()
        assert int(dut.level.value) == len(model), n
        assert bool(dut.full.value) == (len(model) == depth), n
        assert bool(dut.empty.value) == (len(model) == 0), n
        if model:
            assert int(dut.dout.value) == model[0], n
        hits["full"] += len(model) == depth
        hits["empty"] += len(model) == 0
        hits["both_when_full"] += push and pop and len(model) == depth
        if flush:
            model.clear()
            continue
        was_full, was_empty = len(model) == depth, len(model) == 0
        if pop and not was_empty:
            model.popleft()
        if push and not was_full:
            model.append(din)
    dut._log.info(f"coverage {hits}")
    assert all(hits.values()), hits
