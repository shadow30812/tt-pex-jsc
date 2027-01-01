"""Cross-check the schedule and the emitted instructions across strategies."""
from collections import Counter
import pexasm
from partition.search import options
from check import check, need

counts = Counter()
for n in range(1,51):
    for data in (bytes(range(n)), bytes([0xa5])*n):
        for sources,plan in options(data):
            try:
                pair = [pexasm.assemble(s) if s else None for s in sources]
            except pexasm.AsmError as exc:
                need('IMEM holds 64' in str(exc.errors[0]),'unexpected assembly failure')
                counts['capacity'] += 1
                continue
            images = [dict(config=p.config,words=p.words) if p else None for p in pair]
            t,peak,waits,trace = check(images,data,available=2200)
            need((t+2,peak,waits)==(plan['bound_cycles'],plan['peak'],plan['empty_waits']),
                 f'schedule mismatch {n} {plan}')
            counts[plan['packing']] += 1
print(dict(counts))
