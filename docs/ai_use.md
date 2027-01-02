# AI-assisted design and verification workflow

Separate AI contexts set, graded and solved [Tally Four](../tally/README.md).
The solver received the packet and its first submission ran unchanged on the FPGA.
Agents also developed and challenged the scheduler and reviewed the presentation.
The contexts shared a model family and filesystem. No human benchmark is claimed.

For [v1.14](v1.14.md), isolated AI sessions set, graded and programmed Pebble Echo 8 and Reedlink. Both first attempts passed without feedback. The sessions shared a model family and filesystem, with access limited by instructions. Other sessions challenged the baseline, wrote the translator and survey, and reviewed the public replay. No unaided human trial is claimed.

For [v1.13](v1.13.md), separate AI contexts graded and solved the public draw. One solver initially read truncated profiles. Another context wrote five new peripheral declarations and a refusal control after the compiler freeze. The agent that wrote the checker could inspect the ISA and backend. The trials share a model family and filesystem.

For [v1.12](v1.12.md), separate AI contexts set a sensor task, built the grader, and submitted a specialized program and a two-engine solution. One first submission failed and received a failure category. The backend author saw the grader and corrected a separate sampling failure. These roles shared a model family and filesystem. The trial used instructions to isolate contexts.

For the [v1.11 blind trials](independent.md), fresh AI contexts set tasks, graded them and submitted programs. They shared a filesystem and model family. Separation relied on instructions. The graders were frozen before solver access. The 24 first submissions passed 2,400 transactions. No unaided human result is claimed.

Codex wrote the [board adapters and controller scripts](six-experiments.md) and ran the authorized sessions on idle boards. Separate Codex agents developed the randomized learning tests, digital wire stress tests and Lean extensions. The independent endpoints were physical devices. The experimental code and checks share AI authorship.

Codex agents worked on USB, CAN and Ethernet in parallel. The main session integrated their programs, developed the compiler and gateway extensions, and compared the RTL and gate artifacts. The [five experiments](m6-autonomy.md) use simulated peers. These checks do not count as independent human trials.

Codex wrote the [CAN, USB and Ethernet programs and peers](autonomous-transactions.md). Separate Codex audits identified an SPI clock interval that was too short, incomplete timing assertions and stale layout references. No private participant files are included.

Codex implemented the [transaction compiler](partition.md), generated the [gateway](../fpga/gateway/README.md), operated the authorized idle board and checked the records. The UART payload came from a GitHub run ID issued after the compiler freeze. This is a held-out input test. The separate human trial has no recorded score.

A [fresh Codex agent](../tools/fresh/README.md) wrote a 41-word program using the wire contract, ISA and assembler in a separate directory. This was an independent AI implementation. No human programmer took part in the trial. The physical FPGA results include [saved peer records](../fpga/live/README.md).

Codex wrote the [external flash firmware, FPGA adapter and Pi capture tools](../fpga/spi/README.md). The Pi sampled the two mirrored signals on its own clock. The decoder and firmware share an author.

Codex helped trace the last 50 MHz paths, implement the checked buffer edits,
write the sigrok checks and extend the firmware replay tests.
It inspected extracted timing reports, proposed and tested buffer changes,
and compared the two 48 MHz layouts after removing timestamps. It also wrote
the fixed-frame Ethernet and full-speed USB experiments, including the SPI-side enumeration service. Gemini compared a public experimental branch with other entries. I checked timing and test claims against the archived runs. The [experiment log](../tools/timing/campaign.md)
[The timing campaign](../tools/timing/campaign.md) lists the failed trials. The evidence comes from CI and simulation. The original timing campaign predated the physical FPGA tests.

Anthropic's Claude (through Claude Code), Google Gemini and OpenAI's ChatGPT (through Codex)
were used as coding and exploration assistants during the development of PEX— helping
accelerate boilerplate, testbenches, reference models, and LibreLane log analysis under a
spec-first verification workflow.

## Avoiding circular verification

The main failure mode of AI-assisted hardware design is circularity: generating RTL
and tests from the same context so both share the same wrong assumptions. The workflow
was structured to break that loop:

1. **Specification as the sole interface.** `docs/isa.md` and `docs/regs.yaml` are
   normative. The cycle-exact Python golden model (`sw/pexsim`) was developed in an
   isolated session with access only to `docs/`, never to `src/` or the RTL
   testbenches. Disagreements between RTL and model were resolved by updating the
   spec first, then fixing the non-conforming side.
2. **Independent protocol oracles.** Core bus protocols are verified against
   third-party `cocotbext` models (`cocotbext-uart`, `cocotbext-spi`, `cocotbext-i2c`),
   and additional protocols (USB 2.0, NEC, Wiegand, DHT22, TM1637, HD44780, SDI-12)
   are checked against reference decoders built from their specifications rather than
   from the firmware.
3. **Tool-verified claims.** Every metric, timing number, and pass count in `docs/`
   is tied to a reproducible command and pulled directly from simulator, formal, or
   LibreLane outputs.
4. **Clean-state checkpoints.** Passing physical layouts were tagged and archived
   before starting architectural or floorplan changes, and long lockstep campaigns
   were run against frozen git worktrees.

Codex also helped build the [interactive exhibits](../README.md#explore-pex). Their capture exporters use the existing model and firmware. After the Freeze labels the reconstructed receiver delay and links to the original case-study record.

## Where the flow caught errors

Across 45.2M retired instructions in random lockstep and full-chip concurrency tests,
this separation exposed 5 RTL bugs and 5 specification gaps (detailed in
[verification.md](verification.md)). Several process failures were also caught by
independent checks and folded back into the workflow:

* **Formal property mirroring RTL (`F-SPI-4`).** An initial host-bridge formal
  property encoded the RTL's pop timing rather than `regs.yaml`, allowing a real
  `n + 1` pop bug to pass formal proof. An L4 full-duplex UART concurrency test
  dropped a byte ~1 in 10 runs and exposed it. Formal properties are now strictly
  derived from `docs/`.
* **Narrow receiver sampling margin.** An early NEC IR receiver sampled a 1T window
  once (±2.5% tolerance); the independent reference model's timing sweep flagged it,
  leading to a polling implementation with −20%/+25% margin.
* **Live-tree test contamination.** Running long lockstep jobs against an active
  working tree produced 45 non-reproducible mismatches; volume regressions now run
  exclusively from frozen git worktrees.
* **Redundant CI hardening.** Snapshot tags initially triggered duplicate 3–6 hour
  LibreLane runs; `.github/workflows/gds.yaml` now filters strictly on chip-input
  paths and branches.

Using AI assistants compressed the iteration loop on test infrastructure,
documentation, and RTL exploration, while leaving architectural trade-offs (ISA
semantics, SRAM floorplanning, asymmetric codec/CRC partitioning, and verification
sign-off) governed by explicit specifications and independent checks.

Codex drafted the SDF adapter, the public draw rules, the six additional
programs and their pin monitors. The same assistant wrote the expected
annotations. The stock sigrok decoders provide a separate implementation
of the wire decoding. They do not establish that a physical device accepts
the transaction.

Codex also drafted the field-interface programs, the Ethernet packet
compiler and the additional endpoint-zero checks. The packet bench derives
PCAP bytes from simulated pin transitions. The offline tcpdump checks are
independent of the encoder. CoAP uses a local byte check above UDP.
