# Two independent pulse responders at 50 MHz

[Follow-up](../../duel/README.md) A 57-word single-engine program now meets all 42 deadlines. The comparison below preserves the original programs.

G2 and G3 receive independent seven-clock requests. Each must trigger
one six-clock pulse on G13 and G14 respectively within six clocks
(120 ns, before request release). A response must meet both the start
deadline and the pulse width. The first pair starts at clocks 24 and
24 + d, with d ranging from −10 through +10 in one-clock steps.
Two isolated recovery requests follow at clocks 64 and 80.

| Program | Words | Initial on time and correct | Late | Lost | Wrong width | Recovery correct |
|---|---:|---:|---:|---:|---:|---:|
| E0 mirror | 1 | 0/42 | 0 | 0 | 42 | 0/42 |
| E0 computed dispatch | 15 | 28/42 | 10 | 4 | 0 | 42/42 |
| E0 and E1 dedicated | 4 each | 42/42 | 0 | 0 | 0 | 42/42 |

Late, lost and wrong-width counts refer to the initial pairs. The
one-word `mov pins, pins` loop follows both lanes every clock. It meets
the start deadline at four clocks for all 84 requests, but copies the
seven-clock width. The dedicated loops always take five clocks and
generate the required six-clock width.

Computed dispatch samples both lanes every idle clock and can serve both
at once via a shared SET. G0, G1, G4 and G5 must stay low for its jump
table. It resumes polling nine clocks after a hit. Offsets ±1 and ±2
lose the second request, ±3 through ±7 give latencies 11 down to 7 clocks,
and ±8 takes six clocks for the second response. Simultaneous requests
and those separated by at least nine clocks take five clocks apiece.

## Replay

From the repository root, run the model alone with
`PYTHONPATH=sw:sw/tests python3 draw/concurrency/compare.py`. This also
checks model controls at −12, 0 and +12. For the 21-offset three-way
comparison, set `MODELS` and `M6_NETLIST` as in [v1.12](../../docs/v1.12.md).
The simulator script verifies the M6 netlist and cell library hashes.

```sh
set -e
export GRADER="$PWD/draw/concurrency" PEX_GRADER_MODULE=replay
out=$(mktemp -d)
for mode in rtl gate; do
    bash challenge/sim.sh "$mode" "$GRADER/compare.py" "$out/$mode"
    (cd "$out/$mode" && sha256sum -c "$GRADER/traces.sha256")
done
PYTHONPATH=sw:sw/tests python3 draw/concurrency/compare.py "$out/rtl" "$out/gate"
```

With Icarus 13.0 and cocotb 2.1.0, the SRAM RTL and M6 functional gate
captures matched byte for byte for all three programs. Each matched the
cycle model and a separate waveform prediction from the request schedule
for all 21 offsets × 100 samples. The six output bits G13–G18 are sampled
at the falling edge before each rising edge, matching the pre-edge output
of `Chip.step`. Inputs change at that falling edge for the upcoming tick.
Each program runs continuously across offsets in HDL with host SPI
deselected. The model starts fresh per offset.

These are synthetic digital simulations with behavioral SRAM, no SDF and
no metastability model. They compare specific PEX programs. They do not
establish a single-engine lower bound, add a protocol family or measure
physical hardware.
