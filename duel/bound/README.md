# Overlapping two pulse responses on E0

Run from the repository root with assertions enabled. A local Python 3.12.16
run took about 0.7 seconds. The timing contract uses 20 ns clocks.

```sh
time PYTHONPATH=sw:sw/tests python3 duel/bound/check.py
```

## What limits a serial dispatcher?

Consider an idle loop that polls every tick and services all high lanes in
the first nonempty sample. It emits one six-clock pulse per selected lane,
with fixed latency 5 or 6 from the sampled input tick to the visible output.
It ignores both inputs until a fixed poll interval R has elapsed. Take R ≥ 7
to avoid resampling a request. This class permits simultaneous hits and
allows the clear and next poll to share an instruction.

For the [draw](../../draw/concurrency/README.md) initial pair, a later
request at separation k gets sampled at max(k, R) relative to the first.
For R ≥ 12 even k = 10 misses the six-clock deadline. The script therefore
checks both latencies and R = 7 through 12 exhaustively. The best score is
32/42 at R = 7 and latency 5. The previous R = 9 dispatcher gets 28/42.
This bound applies only to that serial policy. E0 can do better.

## How E0 overlaps responses

The assembler in `check.py` generates 57 words including jump-table
padding. G0, G1, G4 and G5 must remain low. A is G2 → G13 and B is
G3 → G14. Side-set updates both outputs as branches execute. Relative
tick zero is the first nonempty poll. Add four clocks for the input
synchronizer and output pipeline when calculating visible latency.

* A alone starts at tick 1. Three JMP PIN instructions test B at ticks
  2, 4 and 6. A falls at tick 7 regardless of which branch was taken.
* B alone starts at tick 2. MOV PC, ~pins tests A at ticks 2, 4 and 6,
  selecting address 55 for B alone or 51 for both. X counts down from
  two, distinguishing the three passes. B falls at tick 8.
* A hit at one of these three checks starts the second response on the
  next tick. Simultaneous requests at the initial poll both start at
  tick 1. After the last pulse, the clearing instruction polls again.

The cycle model matches an independent prediction of all six output bits
for all 21 offsets. All 42 initial requests and 42 recovery requests
pass, half at five clocks and half at six. The firmware has no schedule
input, absolute time check or host assistance.

## Exhaustive finite window

Start each simulation from a fresh installation. On each lane allow
every subset of ticks 0–17 with same-lane start spacing ≥ 13. There
are 34 choices per lane (empty, 18 singles and 15 pairs). All 1,156
combinations pass across 36 samples each. The checker pairs every rise
with its request in order and checks latency, six high samples, release
and idle outputs. This covers 3,264 requests in the cycle model.

The finite sweep establishes neither an unbounded traffic guarantee nor
a general limit on the ISA. At spacing 12, G3 starts at 0 and 12 with G2
at 6 produce G14 rises at 6 and 19. The second response is one tick
late. The bounded sweep and this counterexample are model results only.
