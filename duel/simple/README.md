# Can a simpler sequencer do it?

Yes. A single thread with two input tests, vector writes and programmable
branches matches the [draw](../../draw/concurrency/README.md) deadline.
Run the interpreter and waveform checks from the repository root with
`python3 duel/simple/check.py`. Only the standard library is needed.

| Program | 12-bit words | Initial on time | Late | Lost | Recovery on time |
|---|---:|---:|---:|---:|---:|
| Serial vector | 5 | 30/42 | 10 | 2 | 42/42 |
| Overlap | 27 | 42/42 | 0 | 0 | 42/42 |
| Dedicated | 3 + 3 | 42/42 | 0 | 0 | 42/42 |

## Machine

Each thread starts with a zero PC, delay and output. It executes one
word per tick unless the delay is positive, in which case it decrements
the delay and holds everything else. Bits 11–10 select the instruction.
The target is bits 4–0. Unused fields are zero.

| Opcode | Action |
|---|---|
| 00 | Load PC directly from the two input bits (0–3). |
| 01 / 10 | If A / B is high, jump to target. Otherwise increment PC modulo 32. |
| 11 | Write both outputs from bits 9–8, load delay from bits 7–5 and jump to target. |

Each thread needs a 32 × 12 instruction address space and 10 state bits
(5 PC, 3 delay, 2 output). Two threads need independent fetches and
state. Their identical three-word images could share a dual-read ROM.
A single thread sees G2/G3 and drives G13/G14, A in the low bit. Each
dedicated thread connects only its lane to the low bit. Other outputs
stay low. Dispatch and tests hold the outputs. There is no side-set,
FIFO, data register, host intervention or access to the request schedule.

The model budgets two clocks each for input and output, matching the
four-clock I/O overhead in the [PEX comparison](../bound/README.md).
It assumes single-cycle instruction access and a 20 ns clock. Word
counts measure populated program storage only. This custom machine has
no synthesized area, clock qualification or commercial device mapping.

## What the single thread buys with extra words

Serial handles simultaneous requests together but cannot poll again
until tick 8 after detection. Overlap starts the first lane at tick 1,
tests the other at ticks 2, 4 and 6, and can start it at 3, 5 or 7.
A vector write at tick 7 always ends the first pulse. A simultaneous
pair starts together at tick 1. Dedicated threads dispatch every idle
tick and each return to polling eight ticks after a hit.

The checker predicts all 100 samples for each of the 21 offsets from
the request times. Overlap gives 34 initial latencies of five clocks
and eight of six. Dedicated gives 42 of five. All recovery latencies
are five. Every emitted pulse lasts six clocks.

For overlap and dedicated, a second check scores the high runs in all
1,156 schedules with starts in ticks 0–17 and same-lane spacing ≥13.
Both pass all 3,264 requests. With G2 starting at 6 and G3 at 0 and 12,
overlap resumes polling at 14 and the second G3 response takes seven
clocks. Dedicated still takes five. These results apply to the tested
programs and traffic. They establish no general optimum.
