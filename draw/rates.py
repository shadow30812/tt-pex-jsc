"""Produce rates from edge timestamps. No inference from divider settings."""
import json
from pathlib import Path
from select_tasks import draw
here=Path(__file__).resolve().parent
names=draw(json.loads((here/'round.json').read_bytes()))
print("""# Measured waveforms

Each row combines both 50 MHz digital fixtures. Intervals use the first
and last output change and exclude initial and trailing idle. Clock ranges
use successive rising edges on G13 inside a shift, excluding initial
chip-select setup. Data-dependent gaps are included. Single strobes and
encoded pulse trains do not have a single serial clock.

| Exercise | Output edges per case | Active span (µs) | Adjacent pad changes (ns) | Clock (MHz) |
|---|---|---|---|---|""")
def span(seq):
    return '–'.join(dict.fromkeys(f'{x:.4g}' for x in [min(seq),max(seq)]))
for k in [1,4,7,10]:
    for key,rows in json.loads((here/f'records/aligned-{k}.json').read_bytes()).items():
        i=int(key)
        widths,counts,gaps,freq=[],[],[],[]
        for row in rows:
            edges=row['edges']
            counts.append(len(edges))
            widths.append((edges[-1][0]-edges[0][0])/50)
            gaps.extend((b[0]-a[0])*20 for a,b in zip(edges,edges[1:]))
            if i in (1,2,3,7,8,9,10):
                ts=[b[0] for a,b in zip([[0,0]]+edges,edges) if b[1]&1 and not a[1]&1]
                if i in (2,7):
                    ts=ts[1:]
                freq.extend(50/(y-x) for x,y in zip(ts,ts[1:]))
        print('|',names[i-1],'|',span(counts),'|',span(widths),'|',span(gaps),'|',span(freq) if freq else '—','|')
print("""
The JVC, HT12E and servo simulations use accelerated units. Below are
separate physical Pi GPIO measurements from the Acorn bitstream. They
include kernel timestamp jitter. The JVC value is the median active mark
after the header, HT12E the initial sync mark and servo the pulse period.

| Program | Input | Measured duration (µs) |
|---|---|---|""")
from statistics import median
for line in (here.parent/'fpga/draw/evidence/results.jsonl').read_text().splitlines():
    row=json.loads(line)
    e=row['edges']
    d=[(b[0]-a[0])/1000 for a,b in zip(e,e[1:])]
    value={'jvc':median(d[2::2]),'ht':d[0],'servo':sum(d[:2])}[row['name']]
    print(f"| {row['name']} | {row['value']} | {value:.2f} |")
