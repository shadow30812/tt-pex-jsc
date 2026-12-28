# What PEX did after the layout froze

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

The [44-family release](https://github.com/shadow30812/tt-pex-jsc/tree/v1.3-submission)
stays at 50 MHz. The 47-family update adds HDQ8, Joybus and SHT1x on the same layout.
[Run 52236195914](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52236195914)
matched all 12 RTL and gate traces after the Ethernet timing correction.
The [frozen workflow](../.github/workflows/frozen.yaml) verifies the archived
netlist digest before simulation. The original 12-case comparison
covers three drawn challenges, six Ethernet cases, two peripheral tests and
one learning test. [The first comparison](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52235436503)
predates the Ethernet gap correction in commit 5f86ac3. The electrical
connections are simulated. No board was connected during that replay. The [v1.8 replay](after-v17.md) now covers 26 cases per mode. The [physical sessions](../fpga/live/README.md) have their own logs.

## What happens without management SPI

| Operation | Host preparation | What the chip does next |
| --- | --- | --- |
| [Drawn requests](held-out.md) | Load one 31-word program | Answer matching requests on G0, reject errors and recover |
| ARP or ICMP echo at 40 MHz | Compile a fixed pair and queue four words | Receive on G3, check selected fields and return one Manchester frame on G0 |
| Learn a pulse code at 50 MHz | Drain timestamp pairs, infer the key and load E1 | Reject a changed key, then pulse G0 for 2,000 clocks on a match |
| Joybus and SHT1x at 50 MHz | Load E0 and push a trigger word for each poll | Transmit a command, release DATA and sample the peer |

The tests monitor the management chip select during each autonomous exchange.
The learned request and the three drawn rows do not add protocol families.
Neither do new applications of Ethernet.

## Linux as USB host

[Linux enumeration](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52234577705)
ran at a simulated 20.832 ns period on SRAM RTL. An unmodified Linux kernel
requested the device descriptor twice, tried the device qualifier three
times, read the configuration header and full descriptor, then selected
configuration 1. The test checked sysfs for the configured device. The first
run exposed a missing STALL constant in the adapter. The corrected test checks
the STALL packet on the pins and returns a pipe error to Linux.

The [adapter](../sw/bench/rtl_linux.py) converts local
[USB/IP](https://docs.kernel.org/usb/usbip_protocol.html) control requests
to simulated packets. It returns bytes sampled on G2/G3. Linux handles its
own addressing, so the adapter sets address 7 on the simulated bus.
SPI still supplies replies, CRCs and instruction patches. The adapter allows
time for SPI service between transactions. This covers EP0 enumeration only.
It leaves physical host pacing, other endpoints and electrical behavior open.

A separate scripted test holds both lines low for 10 ms. The service samples
SE0 twice over SPI and restores the address comparison. Address 7 then stays
silent, a descriptor read at zero succeeds and address 3 accepts configuration 1.
This checks recovery from a quiescent configured state with host help.

## Two Ethernet filters

The [current version](recovery.md) checks the full frame and waits 433 clocks. The following results describe v1.4.

[The original compiler](https://github.com/shadow30812/tt-pex-jsc/blob/v1.4-submission/sw/host/pex_station.py) produces 63 E0 words and 62 E1
words per fixture. E0 feeds the reply through the chain. E1 checks the
SFD word, EtherType, last half of the target IPv4 address and both received
FCS words against constants. The first version allowed only 43 clocks between frames. The corrected
program waits 412 clocks (10.3 µs) before transmitting. The checker
requires at least 384 clocks for 96 bit times at 10 Mbit/s.
[Scapy](https://github.com/shadow30812/tt-pex-jsc/blob/v1.4-submission/sw/bench/rtl_station.py) constructs the requests and expected replies.
The test compares all 2,304 reply samples including preamble, padding and FCS.
Both fixtures reject a changed target with a fresh FCS and a flipped FCS bit.

This filter does not recompute the incoming CRC. Unchecked bytes can change
while the old FCS stays in place. Each reply has a fixed peer, identifier
and payload. Reload for another exchange. No general IP stack runs on PEX.

## Learning from edges

E0 captures 12 low pulses on G8 with the existing logic analyzer.
The SPI service drains its four-word FIFO while capture runs.
[The learner](../sw/host/pex_learn.py) receives only edge records.
It unwraps successive 16-bit timestamps, splits widths at their largest
gap, estimates the period by its median and chooses the sampling divider.
It assumes alternating edges, 4 to 16 pulses, a short low for one and
less than one counter wrap per interval. The test crosses a wrap.

The observed key was 0x9B4, the cell 6,400 clocks and the divider 250.
A changed final bit produced silence. With 180 clocks of width jitter,
the original produced a 40 µs acknowledgement. The generated firmware
checks sampled bits and edges. It does not authenticate the sender or
enforce the inferred period.

## Peripheral setup

Both programs use E0 with a pulled-up G0 and a low data latch. Start with
an empty RX FIFO. Each trigger is one TX word. Wait for completion and
drain RX before issuing the next trigger.

* [Joybus](../sw/firmware/joy_poll.pex) uses divider 5 and G0 alone.
  It sends [N64 poll 01](https://sites.google.com/site/consoleprotocols/home/nintendo-joy-bus-documentation/n64-specific/standardcontroller)
  with 1 or 3 µs lows in 4 µs cells. The peer returns 32 bits and a stop pulse.
  Read two words followed by zero on success. A timeout returns FFFF as
  the final word. Discard partial data. The test covers absence, truncation
  after 19 bits and a good poll after each. It checks stop edges only.
* [SHT1x](../sw/firmware/sht_status.pex) uses divider 50 and G1 for SCK.
  It sends the [Sensirion transmission start and command 07](https://sensirion.com/media/documents/BD45ECB5/61642783/Sensirion_Humidity_Sensors_SHT1x_Datasheet.pdf),
  checks ACK and reads one status byte. A NACK returns FFFF.
  Status values 41 and 02 hex followed the missing peer. The test omits
  the optional checksum and measurement conversion.

## Reproduce

Use the frozen workflow for both functional modes. For local RTL run
the following from the checkout with Icarus 13 and the test dependencies.
The Linux workflow needs a disposable Ubuntu runner with a free vhci port.
The local linux suite below runs only the scripted reset test.

```sh
python -m pip install scapy==2.6.1
export PYTHONPATH="$PWD/sw:$PWD/sw/tests:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
for item in held:20 linux:20.832 station:25 learn:20 peers:20; do
  make -C test SRAM=yes CODEC1=yes PEX_CLK_NS="${item#*:}" COCOTB_TEST_MODULES="bench.rtl_${item%:*}" COCOTB_PLUSARGS=-none
  python -m cocotb_tools.check_results test/results.xml || exit 1
done
python -m pytest sw/tests/test_budget.py
python tools/autonomy/display_proof.py --chain
python tools/frozen/mutate.py | diff - tools/frozen/faults.json
```

## Timing and fault coverage

[The timing calculator](../sw/pexasm/budget.py) reads encoded delay and
side-set bits and follows constant X/Y loops. It rejects unsupported
instructions and assumes a ready FIFO during service. One display write
takes 70 ticks. For SPI, repeat the four-tick wrap eight times per byte.
The input sends one byte every 400 core clocks. Assume the first dequeue
takes 1 to divider clocks and four more words fit in the queue.

| Divider | Service clocks | Capacity in bytes/s | Earliest pressure at input byte |
| --- | --- | --- | --- |
| 12 | 384 | 130,208 | No growth |
| 13 | 416 | 120,192 | 105 |
| 25 | 800 | 62,500 | 9 |

At divider 12 the completion bound is 396 clocks from FIFO arrival.
At 13 the [measured bridge](host-independence.md) preserved 105 bytes
of the 128-byte burst before the first mismatch. Pressure predicts
a blocked producer, which can precede a visible loss. The bound excludes
UART reception and pad delay.

The [combined proof](formal.md#coupled-uart-and-display) checks a separate
display bridge. The mutation experiment changes each of the 1,488 firmware
bits once in the software model. A correct request and one bad request
with its low bit flipped exposed 981 changes. The [507 survivors](../tools/frozen/faults.json)
include unexercised paths. Their indices are 16 times the word address
plus the bit number. No equivalence classification was attempted.
These counts are separate from RTL mutations.

## Rechecking all 507 survivors

The follow-up keeps each mutated image running through timeout, recovery, all single-bit request errors and back-to-back valid requests. It compares the output enable and driven level cycle by cycle. Every original image must match the wire contract before its mutants run. The [records](../tools/frozen/survivors.json) retain the row, bit index, word and first differing case.

The longer sequences exposed 66 more changes. Recovery after a low-clock truncation accounted for 33. High-clock interruption or recovery exposed 15, retries exposed 16 and consecutive requests exposed two. This brings the total to 1,047 detected changes out of 1,488 firmware mutations (70.4%). The original two-pattern score was 981.

Of the remaining 441, 72 change an unused timer immediate, 30 change the argument of NOP and 48 change bits outside the single-pin SET window. These classifications follow the instruction fields and configured width. They are not formal equivalence proofs. The other 291 remain unclassified. Keep all 441 in the denominator. The RTL mutation campaign is separate.

From the checkout root, run the following with Python 3.

```sh
python3 tools/frozen/survivors.py > /tmp/pex-followup.json
cmp /tmp/pex-followup.json tools/frozen/survivors.json
python3 tools/frozen/classify.py
```
