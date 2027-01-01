# SPI placement comparison

This is an author-selected engineering experiment. The earlier compiler
capacity sweep and the CFI deadlines were visible before case selection.
Keep these results separate from blind programming trials.

At 50 MHz, both engines start at divider one and wait for a rising G8.
G14, G15 and G16 belong to the transmitter (SCK, active-low select,
MOSI). Send the exact MSB-first bytes under one select in mode zero,
with SCK high for two ticks and low for at least two. No host prefill,
no management traffic between trigger and completion. Measure through
select release. Fresh reset per single shot. No limit on idle-low gaps
other than the total budget.

Compare A, a single engine with inline 16-bit literals and a loop per
pair, B, a fixed split with one 16-bit word per FIFO transfer and a
single output loop, and C, the frozen byte placement compiler. Report
a refusal separately from a measured deadline miss. A and B are manual
assembly templates expanded mechanically, with no search. Neither is an
optimality claim. Retain every design that assembles for pin checking
even when the budget is too short. Check both RTL and functional gates.

Use the first N bytes of SHA-256("PEX Jan1 placement N") in ASCII with
decimal N and no newline. Cases (bytes, clocks) are (2,90), (8,300),
(16,600), (18,660), (22,805), (24,900), (32,1200), (8,240). The separate
CFI experiment exercises runtime selector dependence and recovery. A
seven-bit window is outside the CFI model. It must be refused.
