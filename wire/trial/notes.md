# Fictional sensor operations

All operations follow revision 1 at 50 MHz. Selector bits are numbered from zero at the least significant bit. Unused selector bits have no effect. Each good response falls below the reserved error codes.

## 01 · Rill sediment probe

Read the turbidity bin at one of eight depths. Send 101, selector bits 5 down to 3, then 01. The probe sends a five-bit bin followed by the bin XOR 0x15, both most significant bit first. Set bit 5 of the validated bin to mark a sediment reading. Report BUSY immediately so the caller can choose a different depth.

## 02 · Moth light curtain

Measure shadow depth on one of 32 beams. Send selector bits 0 through 4 followed by 110. The curtain sends a single seven-bit transmission reading least significant bit first. Invert all seven bits so complete darkness reads 127. Retry once if the curtain is busy switching beams.

## 03 · Flint vibration pickup

Read the peak vibration class for one of eight frequency bands. Send 0011 followed by selector bits 7 down to 5. The pickup sends a four-bit offset-binary class and its four-bit complement, each least significant bit first. XOR the verified class with 0x48 to flip its sign bit and set the vibration marker in bit 6. Allow one retry while the peak register updates.

## 04 · Fen moisture strip

Read a soil moisture index from one of 32 electrodes. Send 1100, selector bits 2 through 6, then 010. The strip uses eight clocks per half period and returns one six-bit field most significant bit first. Pass the index through unchanged. There is no check field or BUSY retry.

## 05 · Kite airflow vane

Read the flow octant at one of 16 vents. Send 01, selector bits 3 down to 0, then 1001. The vane sends the three-bit octant twice, most significant bit first each time. Require identical copies and add the 0x60 marker to the accepted octant. A busy vane ends the request on its first attempt.

## 06 · Rill deadline control

Repeat operation 01 with only the delivery budget changed to one cycle. At four clocks per half period, even one full command clock takes eight cycles. The expected result is rejection during admission, before any wire transaction.
