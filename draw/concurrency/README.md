# Two independent pulse responders at 50 MHz

From the repository root run `PYTHONPATH=sw:sw/tests python draw/concurrency/compare.py`
with assertions enabled. Synthetic digital workload in the v1.12 PEX cycle
model only. No host servicing during traffic.

G2 and G3 receive independent seven-clock requests. Each must trigger
one six-clock pulse on G13 and G14 respectively within six clocks
(120 ns, before request release). Measure from the first high input
sample to the first high output returned by Chip.step. Sweep relative
start times from −10 through +10 clocks in one-clock steps. Each pair
is followed by two isolated recovery requests. This samples asynchronous
arrivals at clock resolution and excludes metastability.

| Implementation | Words | Initial requests on time | Late | Lost | Recovery on time |
|---|---:|---:|---:|---:|---:|
| E0 computed dispatch | 15 | 28/42 | 10 | 4 | 42/42 |
| E0 and E1 dedicated | 4 each | 42/42 | 0 | 0 | 42/42 |

Both observe five clocks for separated and exactly simultaneous controls.
The single engine samples both lanes every idle clock and can serve both
at once via a shared SET. G0, G1, G4 and G5 must stay low for its jump
table. During pulse generation it cannot sample a staggered request.
Offsets ±1 and ±2 lose the second request, ±3 through ±7 give latencies
11 down to 7 clocks. The dedicated loops always take five clocks.
This compares specific programs and does not establish a single-engine
lower bound or add a protocol family.
