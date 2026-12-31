"""Audit the template budget without claiming a lower bound on other designs."""
import json
from pathlib import Path
import pexasm
from partition import HERE, compile_pair, gateway
from partition.cfi import placements

spec=json.loads((HERE/'examples/cfi.json').read_text())
target=gateway()[0]
def size(source):
    return len(pexasm.assemble(source).words)

options=[]
for pair,report in placements(target,spec['window_bits'],spec['spi_divider']):
    options.append(dict(alignment=report['placement'],words=list(map(size,pair)),
                        cycles=report['bound_cycles']))
# Count only the bus loops that an inline port would have to retain.
# Ignore selector bookkeeping, register saving and GPIO reconfiguration.
i2c,spi=pair
trim=i2c.replace('mov isr, !null side 0','').replace('push block chain side 0','')
trim=trim.replace('pull block side 0','').replace('push  block chain        side 0','')
assert 'chain' not in trim
body=spi[spi.index('issue:'):spi.index('mov y, osr side 2')]
clocking='.program clocking\n.side_set 2\n'+body
before=[size(trim), size(clocking)]
assert sum(before)>64
selected=compile_pair(spec)[1]
print(json.dumps(dict(inline_fragments=before,inline_total=sum(before),
                      placements=options,selected=selected),indent=2))
