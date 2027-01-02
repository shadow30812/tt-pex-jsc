# Compiling a transaction for two engines

[v1.14](v1.14.md) checks all 10,160 single-bit substitutions in the five v1.13 image pairs, including configuration fields. Run `PYTHONPATH=sw python3 wire/upsets.py`. The two new blind hand-ins are assembly programs.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[The v1.12 sensor challenge](v1.12.md) compares a specialized single engine with handwritten and generated gateways on M6.

[The M6 replay](m6-autonomy.md) matched all 99 SRAM RTL records with functional
gate captures. The five extensions cover bit-field placement, 16-bit I²C
selectors, two-way CAN, USB control writes and variable Ethernet frames.
The [earlier 83 cases](autonomous-transactions.md) are included.
[Eight local comparisons](m6-autonomy.md#local-follow-up-on-the-same-netlist)
updated five CAN cases and added three cases. The protocol count remains 51.

[The fixed USB program](autonomous-transactions.md#usb-from-setup-through-status) can be generated with the [eight-byte example](../sw/partition/examples/fixed.json). The earlier usb-status profile below begins after SETUP.

For fixed SPI frames, the optional [packed example](../sw/partition/examples/packed.json)
uses both bytes of each FIFO word. See the [comparison and limitations](../tools/placement/README.md#packed-compiler-follow-up).

A PEX engine holds 64 instructions. The compiler decides how many bytes
of a fixed frame to put beside the output loop and how many to generate
on the other engine. The two programs communicate through a four-word
FIFO. Use this when a transaction must finish after the host leaves.

## Run a transaction

From the repository root, choose a fresh output directory.

```sh
export PYTHONPATH="$PWD/sw"
work=$(mktemp -d)
python3 -m partition sw/partition/examples/frame.json "$work/frame"
python3 -m partition sw/partition/examples/can.json "$work/can"
python3 -m partition sw/partition/examples/can-inline.json "$work/inline"
python3 -m partition sw/partition/examples/bank.json "$work/bank"
python3 -m partition sw/partition/examples/held.json "$work/held"
python3 -m partition sw/partition/examples/cfi.json "$work/cfi"
python3 -m partition sw/partition/examples/gateway.json "$work/gateway"
python3 -m partition sw/partition/examples/usb.json "$work/usb"
```

Each directory holds two readable assembly programs, two JSON files with
machine words and engine registers, and a placement report. The caller
provides global pin ownership, clock, reset and trigger. See the
[pin harness](../sw/bench/rtl_partition.py) for the setup sequence.

| Input | E0 words | E1 words | Decision and observed RTL result |
|---|---:|---:|---|
| [SPI](../sw/partition/examples/frame.json) | 38 | 37 | Inline four bytes and stream 12. The last two bytes are 5D 0E. CS rose after 586 clocks against a 600-clock budget. |
| [Held-out UART](../sw/partition/examples/held.json) | 32 | 27 | Inline three bytes and stream 15. The last stop bit finished after 761 clocks against 800. |
| [USB status](../sw/partition/examples/usb.json) | 18 | 63 | Generate the eight-byte descriptor packet on E0 and serve retries and status on E1 at 48 MHz. |
| [I²C to SPI](../fpga/gateway/README.md) | 63 | 33 | Route requests and replies through opposite FIFOs. Sycamore returned the live JEDEC ID. |

[Archived gates](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) and [M3 gates](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) each matched five RTL records byte for byte. The runs cover the two frames, a gateway with a changing flash model and both USB lengths. The I²C peer samples midway through SCL high. An earlier test sampled before releasing SCL and returned 7F instead of FF during a stretch.

## Frame language and search

For `spi` and `uart`, supply `hex`, a positive integer
`deadline_cycles` and optionally `checksum` set to `crc16-ccitt`.
The compiler computes that checksum over the fixed payload with seed
FFFF and polynomial 1021 and appends the high byte first. The CRC unit
is free at runtime. The host loads both engines, holds G8 low until
both wait and triggers one frame by raising G8. Both engines halt.
Use G14, G15 and G16 for SPI clock, active-low select and MOSI.
UART sends 8N1 on G13. At 50 MHz the UART bit lasts 80 ns.
SPI is mode 0 with four clocks per bit and gaps between bytes.

The [search](../sw/partition/__init__.py) tries every nonempty suffix up
to 16 bytes. The loop counter fits four bits. E0 produces one word per
suffix byte. E1 emits its local prefix, then pulls those words in order.
The search assembles each pair, rejects either image over 64 instructions
and simulates FIFO events. On simultaneous accesses an empty read or a
full write waits one clock. A blocked producer can resume because the
consumer reaches its pull without waiting for the producer elsewhere.
The search minimizes the larger image, then total words, then completion
time. Eight of 16 cuts passed for each recorded frame.

The report gives peak occupancy, waits and a completion budget including
six clocks for synchronization, output and edge phase. The SPI estimate
is 588 clocks and the UART estimate is 764. Change the SPI budget to 20
to see rejected placements with concrete cycle counts. A 30-byte literal
payload exceeds this template's capacity. Neither rejection proves that
a hand-written implementation is impossible.

## What the special cases check

USB pins the codec to E1. The compiler tries local packet literals and
the existing streamed [status program](../sw/host/pex_usb_status.py).
For eight bytes the inline candidate assembles to 83 words. The older
hand-written attempt used 84. E0 can supply one word every three clocks
while a 16-bit full-speed word takes at least 64. The 13-clock IN latency
comes from measured descriptor cases with a 100-clock prefill. It is
a lookup for two supported payloads. Other payloads are rejected.
SETUP and installation still require host service.

The [ID-CFI extension](../fpga/cfi/README.md) searches two placements for byte alignment. The original three-byte gateway uses a fixed two-way template. A single write and read can
queue two forward words and one return word. The 100,000-cycle allowance
starts at the falling clock after read address ACK. Even the longest
selection uses fewer than 180 E1 ticks at divider 500, leaving over
10,000 clocks for the target and synchronization. This assumes idle
queues, a running clock and a controller that tolerates stretching.
The external peer controls how long the complete I²C transfer takes.

These checks cover the stated templates. They do not synthesize arbitrary
state machines or prove liveness for unrelated firmware. The published
[holdout rule](../sw/partition/freeze.md) used [run 52576860127](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52576860127)
after compiler freeze 2fd81ad. It tests a new input with a known framing
backend. The [human exercise](../tools/human/README.md) is independent.

## Checking every fitting split

Run `PYTHONPATH=sw:sw/tests python3 tools/check_placements.py` from the
repository root. The [cycle-model check](../tools/check_placements.py)
assembles every permitted split for each frame length from 1 to 48 bytes.
It drives the trigger and decodes the output pins for one deterministic
payload per length. All 160 fitting UART placements finished three clocks
inside the bound. All 128 fitting SPI placements finished two clocks
inside it. This checks placement and timing across lengths. It samples
payload values and uses the software model. The gate runs above cover
selected placements.

## Reading a range of registers

The `i2c-registers` compiler generates an SPI reader for a simulated peripheral.
The physical Sycamore bitstream still issues only JEDEC ID reads. Do not
load the register examples onto that board. Their wire formats describe
the test peers and may mean something different to a real device.

```sh
work=$(mktemp -d)
PYTHONPATH=sw python3 -m partition sw/partition/examples/registers.json "$work/registers"
PYTHONPATH=sw python3 -m partition sw/partition/examples/memory.json "$work/memory"
```

Write a one-byte starting address to the I²C target at 0x52. Issue a
repeated START and read one or more bytes. E0 asks E1 for one byte at a
time. An ACK requests the next byte. A NACK ends the read. No extra word
accumulates in the FIFO. E1 retains the next address until a new selection
or reset. A missing or out-of-range address returns FF without selecting
the peripheral. FF can also be valid data, so the controller must check
the address range itself.

| Example | SPI header per byte | Address range | Dummy clocks | E0 / E1 words |
|---|---|---|---:|---:|
| [Registers](../sw/partition/examples/registers.json) | Address with bit 7 set | 0 to 31 | 0 | 63 / 30 |
| [Memory](../sw/partition/examples/memory.json) | 03 followed by the address | 0 to 255 | 8 | 63 / 32 |
| [Bank](../sw/partition/examples/bank.json) | 0B, 12, AB, then the selector | 0 to 255 | 8 | 63 / 38 |

The banked simulation fixes the upper 16 address bits at compile time.
Its example reads within 0x12AB00 through 0x12ABFF. A read past FF
returns FF without wrapping to another page. The longest observed SCL
low interval was 22,100 clocks against a bound of 24,200. The physical
Acorn still uses only the identification command 9F.

Each byte gets a fresh SPI select. These are sequential single-byte
reads. A peripheral that expects one uninterrupted burst needs another
implementation. All three formats use mode 0. The compiler accepts 1 to 7
address bits for the compact header and 1 to 8 for the two-byte header.
The banked format requires eight dummy clocks. The others accept zero through eight. The engine divider rounds up to keep SCK
at or below the requested ceiling.

Start with empty queues and send at most one selector per read.
Allow four E1 ticks per SPI bit, 40 E1 ticks for dispatch and handoff,
and 20 E0 ticks for the target. The deadline covers the SCL-low interval
after the address or data ACK. It excludes the time the controller takes
to clock the byte. The controller must allow clock stretching and resume
clocking. There is no timeout for a controller that leaves mid-bit.

The SRAM RTL test received 12 register bytes and 11 memory bytes,
including error replies. Each peripheral saw eight selects. The longest
low intervals were 8,800 and 19,000 clocks against computed bounds of 11,400
and 22,000. The requested deadlines were 12,000 and 22,000 clocks. The initial test incorrectly timed a whole byte against the
response budget. The [corrected bench](../sw/bench/rtl_partition.py)
measures from the falling edge after ACK to the first rising edge of
the next byte. It checks the SPI header, returned data, number of selects
and absence of management traffic.

[Run 52611731714](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52611731714)
at `8015478` matched seven RTL and M3 functional gate records byte for
byte, including both register formats. The [cycle-model sweep](../tools/check_register_peer.py)
replaces E0 with FIFO requests and tests E1 at divider four. The expanded sweep passed 715 requests across 143 configurations. The original 135 combinations covered the first two formats. Eight more cover the banked reader.

The original comparison missed a short first dummy clock. The interval
was 375 clocks where 500 were required. The reader now holds SCK low
for another tick. Both the cycle model and the pin test check each
rising-edge interval. The original data comparison alone could not
establish the maximum SPI clock rate.

## Late input and hardware CRC

Use [live.json](../sw/partition/examples/live.json) when the last bytes
are unknown at compile time. Supply a constant prefix in `hex`,
`runtime_bytes` from one to eight, and `checksum` set to `crc16-ccitt`.
For one through four bytes, queue one byte per word in E0, low byte
first. For five through eight, pack pairs into little-endian words.
For example, bytes 12 34 56 78 9A become 3412, 7856 and 009A. The high
byte of the last word is ignored for an odd count. Check `input_packing`
in the report before loading. Enable both engines at divider one and hold G8 low for at
least 16 clocks before the rising trigger. The output includes the prefix,
input bytes and CRC-16/CCITT-FALSE in high-byte-first order.

The [search](../sw/partition/runtime.py) tries every prefix split.
E0 must see every byte for its CRC unit. E1 can still emit part of the
prefix directly. Duplicating those constants can reduce FIFO stalls.
The compiler assembles each pair, rejects overfull images and runs the
cycle model with all-zero and all-one inputs. It checks for leftover
words, stalls that prevent completion within 4,096 clocks and differences
in the schedule. Four clocks cover output and trigger alignment after
the model halts. This is a model-based estimate. It assumes the exact
input count is queued and the caller supplies the specified trigger.

| Output | Inline prefix bytes | Words E0 / E1 | Predicted upper bound | RTL clocks |
|---|---:|---:|---:|---:|
| SPI | 4 of 9 | 44 / 37 | 553 | 550 |
| UART | 5 of 9 | 42 / 39 | 639 | 635 |

The [pin test](../sw/bench/rtl_runtime.py) runs identical program words
with inputs 00000000, FFFFFFFF and 70FE118D. It calculates the expected
checksums independently. The observed trailers were F8B4, 617B and 32F5.
There was no management selection after the trigger. Each run starts
from reset. Neither program is a continuous stream processor.

With eight runtime bytes, SPI took 694 clocks against 697 and UART
took 803 against 807. The assembler used 43 / 37 and 41 / 39 words
respectively.

## Choosing one or two CAN engines

The [short example](../sw/partition/examples/can-inline.json) transmits
one zero byte with identifier 0x123. After bit stuffing, exactly 32 bits
remain beyond arbitration. E0 can hold both 16-bit chunks locally.
With `"objective": "fewest-engines"` the compiler selects a 59-word E0
image with no FIFO traffic. Leave E1 disabled. Its one-word halt file
keeps the two-file output format.

The default `balanced` objective minimizes the larger program first.
It chooses a 50-word E0 wire loop and an E1 producer. Above 32 body bits
both objectives choose that pair. Two frames with the same byte count
can require different placements because stuffing depends on the bits.
Inspect `body_bits`, `active_engines`, `words` and `peak` in report.json.
The deadline starts at the winning SOF and assumes an ACK with no faults.
See [arbitration and retry](autonomous-transactions.md#can-arbitration-and-retry).

## Opt-in resource search

[The separate search tool](../tools/placement/frontier.py) accepts a
1–48 byte fixed SPI payload, an optional CRC and a deadline in 50 MHz
cycles. The existing compiler defaults stay unchanged. This example
selects a two-engine placement that releases CS at 211 clocks in the
model. The bound includes two clocks of margin. With 200 clocks the
search finds no admissible candidate.

```sh
export PYTHONPATH="$PWD/sw:$PWD/sw/tests"
work=$(mktemp -d)
python tools/placement/frontier.py "$work/send" --hex 00ff00ff --deadline 213 --crc --objective cycles
python tools/placement/certificate.py "$work/send"
```

Use `engines`, `max_words`, `total_words`, `cycles` or `peak` to choose
the first optimization criterion. Read `summary.json` for the frontier
and refusals. Each active engine has an assembly source. A null image
means leave that engine disabled. [The experiments](independent.md)
describe setup assumptions, the checked subset and the evidence.
