# Verification report

[PEX v1.14](v1.14.md) adds two blind AI programming trials, physical pulse
translation and a stronger 57-word single-engine program that also meets all
42 original deadlines. Run `make echo-challenge` for the quick replay.

The [v1.14 release](https://github.com/shadow30812/tt-pex-jsc/releases/tag/v1.14-submission) records the exact commit and run IDs in `qualification.json`. The new tests compare serial edges relative to FRAME and check final FIFO results over SPI. The cycle model measures publication and halt deadlines. These cases are separate from the 99 partition captures.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[The v1.12 sensor challenge](v1.12.md) compares a specialized single engine with handwritten and generated gateways on M6.

The [v1.11 release notes](v1.11.md) distinguish the new checks from the frozen GDS and earlier 99-case replay.

[Independent experiments](independent.md) describe the later local tests on M6 and their limits.

[Replay the two physical sessions](six-experiments.md) to check 117 in-range flash bytes on Sycamore and 32 Ethernet replies on the Arty. The [learning](unknown-signals.md) and [delayed-edge](wire-stress.md) experiments use simulated peers.

[The M6 replay](m6-autonomy.md) matched all 99 SRAM RTL records with functional
gate captures. The five extensions cover bit-field placement, 16-bit I²C
selectors, two-way CAN, USB control writes and variable Ethernet frames. The [USB ACK-window tests](m6-autonomy.md#usb-control-writes) track the updated firmware separately from those archived captures.
The [earlier 83 cases](autonomous-transactions.md) are included.
[Eight local comparisons](m6-autonomy.md#local-follow-up-on-the-same-netlist)
updated five CAN cases and added three cases. The protocol count remains 51.

[CAN, USB and Ethernet](autonomous-transactions.md) use an external bus model and a management SPI monitor. Their counts refer to test cases on the existing layout.

The [transaction compiler](partition.md) generated both programs for a physical [I²C to SPI gateway](../fpga/gateway/README.md). A Pi on Sycamore read flash ID 01 02 19. PEX handled each request after boot without management SPI. [M3](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577875166) and [the archived layout](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52577527567) each matched five RTL records on functional gates.

[Replay the board evidence](five-minutes.md) with Python. On [Sycamore](../fpga/i2c/random/README.md), the Pi served the I²C target over UART and checked 32 address rejections followed by 32 valid transfers. A second load repeated the same cases.

[The v1.9 firmware](wire-recovery.md) handles USB retries through status OUT and answers two ARP senders without reloading after a rejected frame.

[Nineteen Lean 4 theorems](../formal/lean/README.md) cover the divider, FIFO, serial CRC and queue, output ownership, SYNC logic and stream arithmetic. Seven RTL mutations produced [eight counterexamples](evidence/lean/mutants.log). The [clean proof log](evidence/independent/lean.log) records the dependencies of each theorem.

The [physical SPI test](../fpga/spi/README.md) compared three flash IDs decoded from the Pi GPIOs with the data that PEX returned over UART. Both invalid inputs stayed silent. The capture used two FPGA mirror pins.

[Version 1.8](after-v17.md) covers 51 dedicated families on the existing 50 MHz layout. Its [26-case replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52335236672) passed on RTL and functional gates.

[Five programs on the Acorn](../fpga/live/README.md) include three physical receivers and two challenge programs. The [follow-up tests](after-v17.md) cover consecutive Ethernet replies, a USB retry cache, four single-word programs and the remaining 441 firmware mutations.

[Physical I²C target](../fpga/i2c/README.md) passed 13 cases on the Acorn with a Raspberry Pi controller. Both wires crossed the connector. The FPGA wrapper serviced PEX over internal SPI. The Pi observed 12 clock stretches and both wrong-address probes received NACK.

[Physical serial captures](../fpga/serial/README.md) on the Acorn FPGA matched eight LIN frames and eight short DMX512 packets. The Pi received logic-level bytes directly from PEX. The test excludes LIN and RS-485 transceivers.

[RTL-to-synthesis equivalence](formal.md#rtl-to-synthesis) passed for 5,478 boundary bits in Yosys and ABC. The check assumes matching SRAM reads.

[Follow-up tests](recovery.md) cover queued USB replies during reset and a full-frame Ethernet CRC-32 check on the same layout.

[Physical Acorn test](../fpga/acorn/README.md) used a Pi UART, both PEX engines and
an internal SPI receiver. The first run returned 510 of 512 burst bytes.
With a buffered return path, all 3,343 bytes matched, including three recovery probes.
The FPGA prototype uses the released ASIC RTL with FPGA instruction memories.

[Post-release checks](frozen-challenges.md) cover Linux enumeration, autonomous replies, learned pulses, Joybus and SHT1x. The [combined proof](formal.md#coupled-uart-and-display) connects both engines.

[Host-service tests](host-independence.md) check overload, interrupted frames and delayed service. [Formal checks](formal.md#uart-display-deadlines) cover the two firmware deadlines and compare synthesis with routed logic.

[Bus recovery and two transmitters](bus-recovery.md) covers I²C bus clear, DCC packets at 50 MHz and an S/PDIF stereo pair at 49.150 MHz.

[Six pin tests](line-codes.md) cover MIL-STD-1553 command words and MFM write pulses. MFM counts separately as a line code.

The [register reader](register-reads.md) covers seven I²C devices and SMBus Read Word with host PEC checking.

The [field tests](field-interfaces.md) add six wire formats, two motion
interfaces, two converter reads and an optional I²C line check at 50 MHz.
[Ethernet packet replay](packet-replay.md) sends up to 54 payload bytes at
40 MHz and includes 13 host-built packet examples. These examples share one
transmitter and have a separate count from protocol families.

The [public draw and follow-up](blind-challenge.md) add six SPI-loaded programs at 50 MHz. The tests check four-slot TDM audio and five device transactions on RTL and the archived netlist, with independent sigrok decoding.

## 50 MHz release

[M6](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52675487342) and its [independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52684221896) use revision `f92f4a9` at 50 MHz (20 ns). Both runs measured +1.1551 ns setup and +0.1139 ns hold. The 51-family catalogue includes earlier evidence on the archived v1.9 netlist. Each report identifies the layout it used. See [the physical report](hardening.md) for the three corners.

[The M6 replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686138154) passed all 85 functional gate cases on the new route. The 80 cases at 50 MHz include 15 overlapping sigrok checks. Five USB cases ran at 48 MHz. Ethernet runs separately at 40 MHz. This replay covers a subset of the 51 families.

[Another M6 replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52686133565) matched 53 records between SRAM RTL and functional gates. The programs come from the separate verification branch. These tests overlap the 85-case replay. Timing sign-off comes from extracted STA.

### Earlier v1.9 measurements

The original netlist at 38378f8 came from [run 52041031270](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52041031270). The SDF and earlier functional replay numbers below refer to that generation.

The [firmware replay](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52048872089)
uses the first run's netlist. It exercises the new programs at 50 MHz and
retains the 20.832 ns clock for the USB full-speed suite, the eight earlier
firmware examples and independent sigrok decoding. See the
[protocol matrix](protocols.md) for the limits of each test.

The later pre-ACK-window baseline at `51a7e11` passed 664 software tests. [Sigrok](#independent-pin-decoding) also checked 15 traces on both RTL and the archived 48 MHz gates in [run 52009503520](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52009503520).

See the [protocol matrix](protocols.md) for the tested operation, clock, model, RTL and gate evidence for each family.

The [peripheral tests](device-pins.md) exercise an NES controller,
an HX711 ADC, a flash ID read, SD card entry to idle and two display
interfaces. None required changes to the layout.
[Run 52050595150](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52050595150) passed seven gate tests and five decoder checks at 50 MHz. One case repeats the Microwire read with sigrok.

## Additional firmware checks

[Run 51949373707](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51949373707)
passed all eight gate tests at firmware commit `75c1e9a`. All eight also
passed RTL simulation at 20.832 ns. The software suite passed 577 tests.
The gate job checked the commit, process revision and SHA-256 digest of the
netlist from [run 51924651173](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173).
It loaded the new programs over SPI without rerunning synthesis or layout.
These tests supplement the original 47 gate cases at 48 MHz and 25 at 40 MHz.

The [eight pin tests](firmware_examples.md) first used the 48 MHz netlist from run
51924651173. [Suite E](protocols.md#50-mhz-layout) repeated all eight at 50 MHz. They run separately from the release suite. The testbench
compares pad transitions, checks the SWD response and drives the 1-Wire
presence and HDMI-CEC ACK slots. The model also covers absent devices.

## Delayed simulations on the released layout

The [SDF replay](../tools/sdf/README.md) exercises the 50 MHz layout at two
corners. UART, SPI and I²C run at 20 ns, USB full-speed control transfers at
20.832 ns, and Ethernet at 25 ns. Each run checks both edges at the first
clock buffer against the extracted delays. The standard cells use SDF paths.
The bench converts wire and SRAM output delays into Verilog assignments.
Icarus skips timing checks, so setup and hold still come from static analysis.
See [the replay jobs](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071485970)
for the XML, coverage counts and logs.

## Independent pin decoding

Sigrok checks 45 transaction cases. Each case counts once even if both
RTL and gate traces pass. Some cases use the same decoder. The original SDF
suite checked eight transactions per corner at their operating clocks.
[The expanded run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52127388310) passed
24 cases per corner including six line-code and ten register cases.
Stock sigrok decoders also passed locally on all ten delayed register
captures from each CI corner. These repeats do not increase the count of 45.

| Cases | Clock | What the decoder checks |
| ---: | --- | --- |
| [15 original](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52009503520) | 48 MHz | The transactions listed below |
| [5 peripherals](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52050595150) | 50 MHz | Device commands and replies |
| [4 streams](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52071284643) | 50 MHz | MIDI, Modbus, DALI and RC5 |
| [6 draw and follow-up cases](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52072417529) | 50 MHz | Three drawn transactions and three later examples |
| [10 register cases](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52108747223) | 50 MHz | Seven device reads, two SMBus replies and an address NACK |
| [3 non-SPI selections](diverse-draw.md) | 50 MHz | USB PD GoodCRC, EM4100 tag and native SD CMD0 |
| [2 later examples](diverse-draw.md#unscored-follow-up) | 50 MHz | Qi strength and RC6 bits. SWIM has pin checks only. |

For the register tests, PEX clocks the bus, sends addresses and optional
pointers, then ends the read with NACK and STOP. The simulated peer
supplies the data. Stock sigrok decoders interpret seven device replies.
The host checks the SMBus packet error code and rejects a one-bit error.
The [line-code tests](line-codes.md) use separate pin monitors.

[Suite E](protocols.md#50-mhz-layout) repeated the original 15 decoder cases at 50 MHz on gates. The same transactions also passed locally on SRAM RTL. They count once in the coverage total.

The [sigrok workflow](../.github/workflows/sigrok.yaml) runs 15 existing
transactions twice, once on SRAM and codec RTL and once on the archived
50 MHz functional netlist. The gate job verifies the release commit, PDK
revision and netlist SHA-256 before simulation. Neither job changes the layout.

[The capture bench](../sw/bench/sigrok_capture.py) records one byte per chip
clock. New captures record 50,000,000 samples/s in a .hz file beside each trace.
Older captures without that file used 20.832 ns (48,003,072 samples/s).
The low-speed USB decoder also checks operation at 50 MHz. The playground and full-speed tests use 48 MHz.
[The checker](../sw/bench/sigrok_check.py) sends these bytes to stock
sigrok-cli decoders and checks ordered annotations against fixed values.
Missing captures, wrong payloads and decoder errors fail the job. Download
the binary traces and annotation text from the workflow artifacts.

| Traffic | What sigrok checks |
|---|---|
| UART, SPI, I²C | Seven UART bytes, five MOSI bytes, I²C write to 0x50 and NACK at 0x51 |
| Low-speed USB | Control read, retry, descriptor prefix and status ACK on the shared pair |
| CAN, WS2812 | Two CAN identifiers and payloads, first CRC, eight LED colours |
| JTAG, SWD | TAP scan and IDCODE, SWD mode switch and IDCODE response |
| PS/2, 1-Wire | First keyboard byte and parity, presence and CC 44 command bits |
| MDIO, I²S | Clause 22 write to PHY 3 register 5, two stereo pairs |
| LIN, DMX512, HDMI-CEC | ID 0x12, data and checksum, two DMX channels, address 4 poll and ACK |

The keyboard drives PS/2. Simulated peers supply the debug IDs, USB host
packets, presence and acknowledgements. The CAN trace observes TXD without
an acknowledging receiver. The USB check covers low speed only. These are
independent interpretations of simulated traffic, not additional protocols
or tests on silicon.

To reproduce the RTL check from the repository root, install the test
requirements, Icarus Verilog and Ubuntu 24.04's sigrok-cli package.

```sh
export PYTHONPATH="$PWD/sw:$PYTHONPATH"
export PEX_CAPTURES="$(mktemp -d)"
make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=20 COCOTB_TEST_MODULES=bench.sigrok_capture
python sw/bench/sigrok_check.py "$PEX_CAPTURES"
```

## 48 MHz release

The 48 MHz layout meets the 20.832 ns constraint with +0.7745 ns setup and +0.1136 ns hold. Both exceed the project margins of +0.500 ns and +0.100 ns. The measurements come from extracted static timing analysis.

[The independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51923059828)
of `77b32f4` matched [the first run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51612302152). Both passed 30 gate cases and 10 prechecks.
[The merged build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51924651173)
at `85429ac` passed all 10 prechecks, 47 gate cases at 20.832 ns and 25 at
25 ns. The 48 MHz suite includes scheduled USB enumeration. The 40 MHz
suite covers Manchester and fixed Ethernet frames. The three builds have
identical netlists and LEFs. Their GDS and nominal SPEF files match after
excluding timestamps.

The flow inserts a buffer between `_35204_/Y` and three FIFO loads
698 to 709 µm away. This moved the worst path from instruction bit 12
to bit 0 of engine 1. The HDL and SRAM configuration did not change.
The [campaign report](../tools/timing/campaign.md) records failures and the
[protocol report](../tools/timing/protocol-clocks.md) separates test clocks.

The FF and SRAM regressions retain their 27 ns reference clock. The
48 MHz suite passed all 49 RTL cases, including the configured-state readback. The gate target runs 47 of them,
including scheduled USB enumeration, JTAG, both PS/2 receivers and all
SPI modes. Only RTL exercises the adjacent low-speed timer settings.
After the standard gate job saves its results, the workflow drives the
same routed netlist at 40 MHz and saves 25 Manchester and Ethernet
test cases separately in `ethernet_gate_results`.
The earlier USB layout passed 32 gate cases and another 14 on its archived
netlist. See the linked reports for the exact coverage of each build.

The 25 Manchester and Ethernet RTL tests also passed at 40 MHz.
Gate simulation uses functional cell models. Static timing analysis checks
the extracted design at three corners. Formal properties cover individual
RTL blocks, not USB firmware or post-route equivalence.

This page summarises how PEX was verified, what each method found, and how to rerun it. The
detailed record, with design choices and every failure, is in:
[tests.md](tests.md), [formal.md](formal.md),
[blocks.md](blocks.md), [codec.md](codec.md).

## The idea: independent answers

A test is only as good as its answer key. If the person (or AI session) who wrote the RTL also
writes the expected values, both can share the same misunderstanding. So PEX has four answer
keys, none of them derived from the RTL:

1. **The spec.** `docs/isa.md`, `docs/regs.yaml` and `docs/spec_questions.md` are normative.
   When two parts disagree, the spec decides; when the spec was silent, a rule was written
   into it first, then the wrong side fixed.
2. **The golden model** `sw/pexsim` and assembler `sw/pexasm`, written from `docs/` only, by
   a separate AI session that never saw `src/` or the RTL tests. It is cycle-exact.
3. **Third-party bus models**: `cocotbext-uart`, `cocotbext-spi`, `cocotbext-i2c`.
4. **Reference models written from the protocol standards**: USB 2.0 low speed
   (`sw/tests/test_codec.py`), NEC infrared (`sw/tests/nec_ref.py`), CRC by long division
   (formal F-CRC-1), and the Bosch CAN 2.0 specification (`sw/tests/can_ref.py`).

## Levels

| Level | What | Where | Result |
|---|---|---|---|
| L1 blocks | FIFO (depths 2/4/8), divider, pins, host SPI bridge, CSR block and FF/SRAM instruction memory against Python references, random stimulus | `test/unit` | 11 parameterized cases |
| L2 model | Every opcode, timing rule and corner case of the spec, on the model | `sw/tests` | 834 tests |
| L3 lockstep | Random legal programs, configs, pin owners and host traffic; RTL and model compared **every cycle** (pads, retirements, then architectural state); host recovery halts, reloads and restarts stuck engines | `test/lockstep` | 8687 seeds, **45.2 M retired instructions**, last two chunks (SRAM and flip-flop IMEM) clean; codec variants clean |
| L4 protocols | Firmware from `sw/firmware` loaded over the real SPI bridge, against the bus models above; two protocols at once with random host traffic, including both ends of an SPI and an I2C bus on one chip, two I2C controllers racing (arbitration), and a UART-to-SPI bridge with the host idle; a logic analyzer whose time stamps match the bench to the cycle; I2C with two-cycle spikes (54 ns at 27 ns) on SDA/SCL (PIN_FILT on: exact; off: fails); reset in the middle of a transfer, then reload | `test/test.py`, `test_pairs.py`, `test_reset.py`, `test_host.py` | 30 baseline cases; four need the codec and are exercised on the codec builds |
| L4 SPI modes | Both SPI roles in modes 0–3 against `cocotbext-spi` at 27 ns | `test/test_spi_modes.py` | 8/8 on both flip-flop and SRAM+CODEC1 RTL |
| L4 UART-to-SPI bridge | 32 bytes per SPI mode at 27 ns, monitored for host SPI traffic during the transfer | `test/test_pairs.py`, `test/test_uart_spi_bridge.py` | 4/4 on both RTL builds, 0 host frames per mode ([measurements](tests.md#uart-to-spi-bridge-and-usb-deadline)) |
| L4 USB deadline boundary | Adjacent timer settings at 27 ns, with FIFO service over the hardware host SPI interface in simulation | `test/test_usb_turnaround.py` | 2/2 on submitted RTL ([measurements](tests.md#one-timer-tick-across-the-usb-deadline)) |
| C coverage, mutation | Verilator coverage; 40 source mutants | `test/coverage`, `test/mutation` | 78.9 % lines/branches; 28/37 mutants killed, 28/29 that can fail (section below) |
| L5 gate level | 30 cases on the hardened netlist (19 protocol, 8 paired, 1 reset, 2 host) | `gds` workflow (`gl_test`) | pass |
| F formal | k-induction (unbounded) and BMC with SymbiYosys | `formal/` | 16 induction properties and three bounded properties, with mutation checks described in [formal.md](formal.md) |

Formal properties, all proven unbounded unless noted: FIFO level, flags and data order (both
push ports); a pad is driven only by its owner, open drain never drives high, outputs 0 in
reset, 2-cycle input latency; divider first tick and tick spacing for all 16-bit INT; no pad
driven until PIN_OWNER is written whatever else the host does (F-RST-1); the host bridge acts
only on complete words of well-formed frames, with the right address and data, and pops
exactly what it sends (F-SPI-1..4); instruction issue timing of a real engine with all inputs
free (F-ISS-1..2); an ISA retirement checker, the effect of every register instruction against
isa.md section 5 with any program (F-RET-1..2, BMC to depth 12); the CRC unit equals long
division (F-CRC-1, with [bounds by CRC configuration](formal.md#properties)).

## Coverage and mutation

**Code coverage** (Verilator, chip tests and lockstep regressions merged,
`test/coverage/summarize.py`): 78.9 % of line and branch points (748/948) and 58.3 % of toggle
points (10,539/18,092). FIFO 100 %, divider, IMEM, reset synchroniser and top level 100 %,
host bridge 95 %, CSR 78 %, engine 77 %, pins 72 %, CRC 71 % (lines and branches).

**Mutation testing** (`test/mutation/mutate.py`, seed 1,
[results_1.md](../test/mutation/results_1.md)): 40 of 496 candidate mutations, each in its own
git worktree, against the chip tests and lockstep regressions of the default build. The
first run (commit 0dfbe5e) killed 21 of 37 live mutants and named ten gaps; tests were added
for them and the same 40 mutants were run again on commit e111dff (`--rev` pins it): 3
stillborn, 37 live, **28 killed (76 %)**. The 9 survivors:

| Survivors | Group | Mutants |
|---|---|---|
| 3 | Code not compiled in the default build (codec, engines without CRC); the lockstep `nocrc` scenario now checks the CODEC1 engine's traps | 6, 15, 38 |
| 5 | Equivalent: a feed of zero bits, step_done read only while stepping, a loop bound into a nonexistent bit, `n > 16` where n <= 16, an error bit always cleared before it is read | 5, 11, 12, 26, 27 |
| 1 | Register-write auto-increment: no simulation test writes two registers in one frame; formal F-SPI-1 proves it | 14 |

Of the 29 mutants that can fail in the tested build, 28 are killed (97 %), and the one left
is covered by a proof.

## What was found, by method

| # | Found by | What | Kind | Fix |
|---|---|---|---|---|
| 1 | L1 pin bench | Shortening a pin's glitch-filter length while its counter was past the new length left the pin stuck | RTL bug | compare `count + 1 >= L` |
| 2 | L3 lockstep, seed 113 | `out pindirs, 16` on an empty OSR: `min(16, cnt + n)` computed in 5 bits wrapped to 0, so an empty OSR looked full (same in IN) | RTL bug | 6-bit saturating sum |
| 3 | L3 lockstep | IMEM contents before loading: X in RTL, 0 in the model | spec gap | spec: host must load every reachable word |
| 4 | L3 lockstep, seeds 201-204 | `CTRL.restart` acted one edge after the write in the RTL | spec gap, RTL changed | all host-write effects land at the write's edge |
| 5 | L3 lockstep volume | SYNC barrier with differing masks: whose mask counts? | spec gap, model changed | an engine is released when all engines in its own mask arrived |
| 6 | L3 codec lockstep | A blocked `out codec` ORed undefined data into the codec TX buffer | RTL bug | gate the write on retirement |
| 7 | L3 lockstep volume | A host TX FIFO write in the same cycle as a chained push was lost | RTL bug | second FIFO push port; formal extended |
| 8 | L3 lockstep volume | CRC width change without `crc init`: which bits of R count? | spec gap, model changed | spec: bits above W ignored |
| 9 | L3 lockstep volume | A halted engine waiting at `sync` kept its arrival bit | spec gap, RTL and model changed | a halted engine has not arrived |
| 10 | L4 concurrency, 1 run in 10 | The host bridge popped n + 1 RX words for an n-word read; a byte arriving just before a frame ended was lost | RTL bug | pop when the host clocks the word's first bit; F-SPI-4 rewritten from the spec |

Totals: **5 RTL bugs, 5 spec gaps**, plus bench bugs (listed in [tests.md](tests.md)). Every one has a
regression: the seed, a directed model test that fails on the old model, or a unit test that
fails on the old RTL.

Two lessons kept:

- Bug 10 had passed formal: F-SPI-4 had been written to match what the RTL did, not what
  `regs.yaml` says. The property was rewritten from the spec and then failed on the old RTL.
  Rule since: every property is written from `docs/`, never from the RTL.
- Bug 10 also disappeared when debug reads were added, because they moved the timing. Only
  passive watchers keep a timing bug reproducible.

## Rerun

```bash
. ./env.sh
python -m pytest -q test/unit                         # L1
python -m pytest -q sw/tests               # L2 (and firmware on the model)
python -m pytest -q test/lockstep -k regression       # L3 regressions; volume.py for volume
make -C test                                                # L4: test.py, test_pairs, test_reset, test_host
make -C test SRAM=yes CODEC1=yes                            # L4 on the submitted build
make -C test COCOTB_TEST_MODULES=test_spi_modes             # L4: both SPI roles, modes 0–3
sh formal/run.sh                                       # F (about a minute)
python -u test/mutation/mutate.py --n 40 --seed 1 --jobs 3   # mutation (~40 min, worktrees)
```

## Reproducing the 40 MHz fallback

Commit `d83fe0d` keeps the 37 MHz design's RTL and SRAM locations. At 25 ns the control
missed setup by 0.571 ns. Excluding `sg13cmos5l_buf_1` let the resizer choose stronger
buffers. The worst path now runs from engine 1 instruction bit 2 to engine 0 TX FIFO word 2,
bit 13. The old worst path ended at engine 1's output shifter.

[Run 50882392677](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50882392677)
and [run 50930195455](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50930195455)
both measured +1.278 ns setup and +0.114 ns hold with zero total negative slack.
Both passed precheck and all 30 functional gate tests at 25 ns. Extracted timing comes
from STA. Slow-corner fanout, slew and capacitance violations fell from 228, 131 and 44
to 221, 109 and 6. The 37 MHz submission remains separate.

Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=25` for RTL and
`bash tools/timing/report.sh /path/to/GDS_logs` for the extracted reports.

## 41 MHz with one stronger NOR gate

At 24.390 ns, the 40 MHz design passed setup by 0.222 ns, short of the 0.500 ns target.
The weakest three-input NOR on the critical path drove five loads spanning over 500 µm.
Its slew measured 3.394 ns against a 2.507 ns limit. The placement step in
`size_long_nor.tcl` selects that driver by connectivity and span before detailed placement.
Changing its drive strength from 1 to 2 cut its delay from 2.672 to 1.293 ns.

Commit `b2379f2` passed [run 50989726918](https://github.com/shadow30812/tt-pex-jsc/actions/runs/50989726918)
and [run 51007478400](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51007478400).
Both had +1.239 ns setup and +0.105 ns hold, zero TNS, clean routing, LVS and antenna checks,
and passing precheck and functional gate tests. Hold cleared the target by only 4.7 ps.
Slow-corner fanout, slew and capacitance violations remain at 225, 104 and 7.
Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=24.39` to reproduce the RTL test.

## Protocol operating points and limits

Low-speed USB passed at 50 MHz. Full-speed enumeration uses 48.003 MHz and
10 Mbit/s Ethernet uses 40 MHz on the same layout. See the [test matrix](protocols.md)
and [proposed extensions](protocol-limits.md).

## Extended functional checks

The [field workflow](../.github/workflows/field.yaml) runs 16 digital
interface cases at 50 MHz, 17 Ethernet cases at 40 MHz and three USB cases
at 48.003 MHz in each mode. The latter include two existing endpoint-zero
tests and [one longer sequence](usb_full_speed.md). The packet bench reads
the Manchester signal and writes PCAP files. Compare the two sets of files
before counting the examples. These suites use functional cells, separate
from the delayed replay.
