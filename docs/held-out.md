# Held-out turnaround challenge

## Rules before the draw

Use [quicknet round 35211092](https://api.drand.sh/v2/beacons/quicknet/rounds/35211092)
at 05:44:00 UTC on 28 December 2026. Take SHA-256 of the 48 signature
bytes. No redraw. For each of three rows i = 0, 1, 2 use digest bytes
at offsets 4i through 4i+3 as A, B, C and D.

The invented bus has a pulled-up shared data wire G0 and a peer clock
on G8, idle low. The peer sends 8 + (A modulo 5) bits, MSB first, with
20 + (B modulo 13) chip clocks per half period. It changes data on
falling edges and releases G0 on the last falling edge. The valid
request is the low bits of 256C + D at the chosen width. PEX must
recognize the request and reply on G0 without management traffic.
Start the reply 8 to 24 chip clocks after the last falling edge.
Return B, LSB first, as eight 32-clock cells. Drive low for 8 clocks
for a zero and 20 for a one, then release for the rest of each cell.
Never drive high.

Load one new program per row after the draw. Each must fit 64 words.
Use the 50 MHz SRAM build and archived v1.3 functional netlist.
For each row test a valid request, every single-bit corruption, a
truncated request with clock stopped low, a clock stuck high and a
valid recovery request after each fault. Allow 256 idle clocks after
an incomplete request. Reject any extra low pulses. A row scores only
if both modes pass every check. Report failures and retain the samples.

This evaluates a parameterized wire contract. It is a single-author
experiment. No independently recruited firmware author participated.

## Results

[Rules](https://github.com/shadow30812/tt-pex-jsc/commit/d9f7335) and
[checker](https://github.com/shadow30812/tt-pex-jsc/commit/ab59bb1)
preceded the draw. [Run 52233945882](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52233945882)
scored 3/3. All 81 transaction records matched between SRAM RTL and the
archived routed gates. Local functional replay of the archived synthesis
netlist produced identical records too. The first low arrived 17 clocks
after release in every successful exchange.

| Request (hex) | Bits | Half period (clocks) | Reply (hex) | Transactions |
| --- | --- | --- | --- | --- |
| 370 | 11 | 21 | 76 | 27 |
| 396 | 12 | 23 | ED | 29 |
| 371 | 10 | 29 | A5 | 25 |

Run `python tools/blind/held.py` against the saved round to regenerate the
programs. Each uses 31 words. See [replay instructions](frozen-challenges.md#reproduce).

Both [local delay replays](../tools/sdf/README.md#drawn-responders)
passed the three rows. The clock probes measured the expected wire and
cell delays at both corners. Icarus omits timing checks and the SRAM
model covers output delays only. Static timing remains the signoff check.
