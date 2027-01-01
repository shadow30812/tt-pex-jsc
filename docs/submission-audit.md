# M6 submission audit

Three independent AI reviewers examined the silicon, firmware and verification at
`276c66d`. These checks found two ways to lose state outside the scheduled
examples. Keep the following limits in mind before connecting a host.

## Reading registers over SPI

M6 prefetches the next register at the end of a read. A two-word read from
0x4F returns 0x4F and 0x50 but also pops RXFIFO at 0x51. In a top-level
SRAM RTL simulation, the FIFO level fell from one to zero and a subsequent
read returned zero. Omitting that burst returned the original 0xBEEF.

Exclude write-only TXFIFO at 0x50 and 0x70 from dumps. The updated Python
driver rejects reads spanning either address before asserting chip select.
Read FIFO levels at 0x52 or 0x72 and use dedicated pop commands for data.
An interrupted RXFIFO read may already have consumed a word.

Allow at least one full SCK period after asserting CS before starting
the bit loop. Keep SCK at or below one eighth of the core clock and
keep the core clock running through reset. At 50 MHz, a simulated
6.25 MHz SCK with only 3 ns of CS lead returned an incorrect ID.
The test does not establish a silicon minimum. Supply a half-period
delay callback if the bit-bang operations alone cannot meet these times.

### Experimental RTL after M6

On the experimental branch only, a speculative fetch records whether the
selected engine had a word. The host consumes that head at the synchronized
sixteenth data bit. Truncation leaves it intact and an empty snapshot cannot
consume a later arrival. Dedicated C8/D8 commands retain first-bit semantics.
See [the pin regression](../test/spi_retire.sv) and F-SPI-5 in
[the SPI proof](../formal/check_spi.sv). Keep the host guard for M6.
No frozen layout contains this change.

## USB status ACKs

The audit found that the original control-write scripts could associate
an unrelated ACK with a pending write after missing the intended ACK.
The revised [control-write firmware](m6-autonomy.md#usb-control-writes)
keeps the write pending for retry and limits ACK acceptance to the first
complete handshake in the response window. The line engine closes the
window after processing the next packet. A fresh status IN opens a new one.

Keep these scripts on a scheduled, isolated peer. They still lack USB
bus-reset recovery, general endpoints and arbitrary control requests.
The ACK window was checked on the digital model and by pin tests, without
a physical USB host.

## What the timing margins cover

The [slow-corner report](../tools/timing/m6-electrical.tsv) includes 21
SRAM inputs and four SRAM outputs outside the characterized slew or load
range. Inputs reached 0.835 ns against 0.5952 ns.
Output loads reached 0.076690 pF against 0.064 pF. The second
reported setup path starts at an over-limit SRAM output. The positive
slack relies in part on extrapolation. Review the macro models and
loads before using that margin to raise the clock. All three corners
use nominal interconnect extraction.

## Rechecking results

Run `python3 tools/replay_board.py` and `cd sw && python3 -m pytest -q tests`
from the repository root with the [test dependencies](setup.md).
The stricter replay checks the QRY signature and stretch positions.
The Pi observed I²C. It did not probe all four SPI wires.
The SPI decoder check now rejects extra bytes. The 99 matched RTL and
gate cases have 84 distinct JSON contents because several cases record
the same summaries. Functional gate simulation does not measure path delays.
