# A second programmer changes the wire

[Open the trace lab](lab/index.html) from an extracted checkout. The nine
steps use recorded **model** changes. Pick a request, switch reply order or
use the arrow keys. No server is needed.

## What the participant saw

[Contract](packet/README.md) · [wire rules](packet/spec.md) · [first E0](entries/e0.pex) · [first E1](entries/e1.pex)

The program takes a FIFO byte, sends it MSB first and waits through a
data-dependent READY interval. E0 tests READY once after the longest
permitted delay. A held READY is essential. Sixteen input bits put the reply
and its complement in ISR. XOR with a byte-swapped copy yields all ones
exactly when the pair is valid. The complement misses paired bit flips.
Y and OSR preserve the command and retry flag. E1's four instructions
service PULSE even during timeout. No host writes intervene.

For AF, the peer first returns 59 A7. The expected inverse is A6. E0
discards the reply and retries. A6 59 passes and word 04A6 reports success
on attempt two. The model's longest observed completion across the eight
requests was 6,007 clocks (120.14 µs). No worst-case bound is claimed.

## Change the peripheral

After grading we reversed the wire order within each reply byte. An
[edited program](lsb/e0.pex) reverses ISR and isolates the low byte in
the success path. It grows from 47 to 48 words. E1 stays identical. A
non-palindromic byte read with each mismatched program gives the wrong
record, even though the complement passes. This second profile is an
engineering change, not another blind success.

The [grader](grader/score.py) checks FIFO publication time in the cycle
model. HDL uses SPI to load and eventually drain one word. It checks the
result after a fixed wait, without a cycle-exact FIFO deadline assertion.
RTL and M6 archives agree byte for byte. Serial changes agree with the
model relative to FRAME. Echo timing is checked independently in each
run because the host schedules differ. No physical Pebble peer was used.
