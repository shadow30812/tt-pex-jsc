# Tally Four on an unchanged FPGA

A parking sensor sends four occupied bits followed by their complement.
Reply with one pulse plus one for each free space. A bad complement must
produce silence, and the next request must work without a reset.

[Rules](rules.md), packet, checker and model were frozen at 026f640 before
an isolated AI solver received the packet. The [first answer](tally.pex)
and randomized case order were frozen at b741c0b before deployment.
The setter, grader and solver used separate contexts in the same model
family on a shared filesystem. Isolation relied on instructions. This
tests AI programming with a supplied packet, without a human trial.

The solver used 32 words on E0. It waits 15 ms into each low pulse and
samples once to distinguish 5 from 25 ms. A single volatile load on
Welland Sycamore's Acorn ran all 24 requests without management traffic.
All 16 occupancy values returned the correct count. Eight one-bit errors
were silent and the valid request immediately after each succeeded.
First reply edges arrived 73.034–82.933 ms after the eighth falling edge
(allowed 50–100 ms). The [board was restored](evidence/restore.txt).

Run `make judge` from the repository root to rebuild management frames,
check frozen hashes and regrade the [raw records](evidence/results.jsonl).
Pi GPIO3 times record software writes and GPIO4 times are kernel edge
events. This is a physical FPGA test with no independent wire analyzer.
The replay checks the recorded bitstream digest against the rules.
It does not reconstruct the private bitstream or rerun the board.

`make judge-full` also runs the checker controls and all 256 bytes at
three simulated timing profiles with the divider scaled from 25000 to 4.
Those 768 frames are separate from the board observations.
