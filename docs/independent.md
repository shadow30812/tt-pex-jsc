# What fits on the frozen M6 design?

See [v1.14](v1.14.md) for two later AI trials with separate setters, graders and programmers. Both first submissions and both packet manifests are public. These results are separate from the trials below.

[The v1.12 sensor challenge](v1.12.md) compares a specialized single engine with handwritten and generated gateways on M6.

These follow-up experiments use 50 MHz and unchanged chip sources from
[v1.10-submission](https://github.com/shadow30812/tt-pex-jsc/tree/v1.10-submission).
The [layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52999328461)
comes from 4fa0331. The experiments add software, simulations and proofs.
The release, 51-family count and [electrical and register limitations](submission-audit.md)
are unchanged. No new physical measurements were made.

## Can a fresh programmer meet a timing contract?

Three fresh AI solver contexts submitted 24 programs. Each received only
a task packet, the ISA and an assembler. Separate setter and grader contexts
froze each task set and its grading program before solver access. They shared
a model family and filesystem with instruction-based separation. The solvers
could test their own code and received no feedback before scoring. This
measures AI-assisted programming under those conditions. No human participated.

| Packet | First submissions | Per program | Words |
|---|---:|---:|---:|
| Three-strobe arithmetic, two solvers with ten programs each | 20/20 | 60 replies and 52 required silences | 43–62 |
| Four different wire tasks, one solver | 4/4 | 40 transactions | 12–32 |

All 2,400 transactions passed the frozen Verilator grader. Each program
ran continuously on E0 with only G0 assigned for output. Each test included
a silent-program negative control. The first packet shares one interface
across twenty rules. Eight rules retain state. The setter and grader agreed
exhaustively on the arithmetic for all legal states and inputs. The programs
themselves were tested on a finite sample. The second packet covers clocked
input to asynchronous output, pulse-width classification, per-strobe parity
with selectable polarity, and variable-length accumulation with rollback.
The four programs took 12, 15, 15 and 32 words respectively.

All 24 complete edge traces matched on Icarus SRAM RTL and functional
M6 gates. For the first twenty programs, shifting peer transitions to
1, 5 and 9 ns after the falling clock edge also preserved every sampled
RTL trace. This digital sweep does not model metastability. Tasks 09
and 20 also matched with fast-min and slow-max SDF using the adapted
M6 delay models. The replay covers 98,810 cell arcs, 64,068 interconnects
and 32 SRAM outputs. Icarus omits 1,802 timing-check blocks. Internal
SRAM timing is outside this replay.

[Trial digests](evidence/independent/trials.json) identify the packets,
graders, first hand-ins and traces. The source hand-ins and hidden inputs
remain local. These results are separate from earlier AI trials. No score
combines them with the human benchmark.

## How should a compiler spend the second engine?

The [search](../sw/partition/search.py) considers inline data, counted
repetition of an exact block, single-byte FIFO transfers and packed pairs.
It folds an optional CRC at compile time. The objective defaults to fewest
engines, then smallest maximum image, smallest total image, shortest bound
and lowest peak occupancy. Each feasible plan reports the nondominated
costs. The search is exhaustive only over the enumerated templates.

The optimizer met seven of the [eight prior budgets](../tools/placement/contract.md).
The 240-clock budget for eight bytes was refused. The search was added after
those budgets were known. For 16 bytes it used 58 words on E1 alone and
released CS at clock 557. A 48-byte repetition of PEX needed only 18 words
and 1,718 clocks. The 48-byte ascending sequence plus CRC needed 56 and 58
words and 1,713 clocks. [All 13 runnable images](evidence/independent/search.json)
matched the model on SRAM RTL and functional gates at every sampled clock.

## Can the wire transfer exceed instruction memory?

E0 complements a decrementing counter, updates CRC-16/CCITT-FALSE and
feeds E1 through a four-word FIFO. E1 samples pause at word boundaries and
sends mode-zero SPI. G8 starts the transfer. With pause asserted for 512
clocks starting at clock 160, the transfer finishes 462 clocks later because
E1 first finishes the current word. All six traces reached FIFO occupancy
four in the model and drained correctly. The two engines use 13 and 11 words.
The CRC trailer adds two bytes to the indicated payload sizes.

| Payload bytes | Release | With pause | Trailer |
|---:|---:|---:|---|
| 256 | 8,908 | 9,370 | B3FD |
| 1,024 | 35,404 | 35,866 | 7697 |
| 4,096 | 141,388 | 141,850 | 648A |

A second version samples G10–G12 at launch and XORs the request into every
word before CRC. Requests 0, 3 and 7 returned different 256-byte streams
with trailers B3FD, F82F and 1D17. E0 grew to 18 words. All three paused
transfers took 9,370 clocks. [The captures](evidence/independent/streams.json)
measure structured generation. Arbitrary data would require a source.
The management SPI monitor remained idle after initialization.

### Arbitrary input from a live simulated peer

The [byte-wide source](../tools/placement/bridge.py) holds G0–G7 stable
with G8 high until E0 acknowledges on G17. It lowers G8 and waits for
the acknowledgment to drop before advancing. E0 inverts each 16-bit
word, computes its CRC and hands it to E1. The two engines need 18 and
11 words. A [reactive driver](../tools/placement/peer_pins.py) checks
each acknowledgment and every SPI clock against the model. The three
pseudorandom input streams use lengths fixed at assembly time. The
512-clock output pause filled the model FIFO and delayed an input
acknowledgment by up to 456 clocks. The 256, 1,024 and 4,096-byte
payloads produced trailers B1D4, 62E4 and 2023 in 9,370, 35,866 and
141,850 clocks respectively. [Capture digests](evidence/independent/peer.json)
cover both the handshake and the serial output.

## How much peripheral behavior fits in registers?

Both [targets](../sw/bench/memories.py) store two volatile bytes, initially
FF FF. They alias addresses by parity. No external flash or persistent
storage is involved. [Pad tests](../sw/bench/rtl_memories.py) compare
returned bytes against independent Python state and monitor management CS.

* The [I²C page](evidence/independent/page.json) uses 63 and 41 words.
  A cocotbext-i2c controller with a stretch-aware sampler checks an
  unacknowledged address and four write/repeated-START/read sequences
  at each of 100 and 400 kbit/s. Five-byte sequential reads check wrap.
  Writes take effect per byte. The page has no write-cycle busy state.
* The [SPI NOR subset](evidence/independent/flash.json) uses 56 and 63 words.
  Five sequences check write enable, disable, status, single-byte programming,
  24-bit address parity and five-byte reads. Disabled writes have no effect.
  Programming can clear bits only. The test uses full bytes, mode zero,
  at least 16 clocks per half-period and 80 additional clocks before each
  byte. MISO is dedicated. There is no erase, busy interval, protection,
  partial-command recovery or arbitrary opcode support.

## What does a certificate establish?

The [checker](../tools/placement/certificate.py) takes a separate fixed-frame
contract and a certificate containing raw images, configuration, setup
assumptions, resource bounds and a waveform digest. It decodes a restricted
instruction grammar without importing the assembler, compiler or model.
It checks counted branches, exact launches and termination, payload,
ownership, FIFO progress and the completion bound. It rejects a pull with
no possible producer, unused payload and a deadline overrun. The assumptions
include empty FIFOs, both dividers at one, a shared trigger and no host
activity. When supplied, captures must show the same trace and no management
frames. A static certificate alone cannot establish the external setup.

The schedule sweep checked 162 inline, 256 byte and 588 pair candidates.
Another 1,716 exceeded capacity. For every emitted case the test changes
each opcode in turn and separately corrupts the setup, FIFO and time claims,
capacity, digest, deadline and observed trace. The [Lean checks](../formal/lean/README.md)
cover local FIFO progress, data on retry and counter arithmetic. They do
not prove the Python checker or the entire processor.

## Reproduce locally

From the repository root in the simulation environment, use a fresh output
directory. Supply the three verified gate inputs described in the
[placement instructions](../tools/placement/README.md) for gate replay.
Without them the script stops after RTL. The AI trials stay separate.

```sh
cd sw && python -m pytest -q tests && cd ..
work=$(mktemp -d)
PACKED=1 EXTENDED=1 bash tools/placement/run.sh "$work/results"
bash formal/lean/check.sh "$work/proof"
bash formal/lean/negative.sh "$work/controls"
```
