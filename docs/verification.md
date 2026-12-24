# Verification report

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
| L2 model | Every opcode, timing rule and corner case of the spec, on the model | `sw/tests` | 565 tests |
| L3 lockstep | Random legal programs, configs, pin owners and host traffic; RTL and model compared **every cycle** (pads, retirements, then architectural state); host recovery halts, reloads and restarts stuck engines | `test/lockstep` | 8687 seeds, **45.2 M retired instructions**, last two chunks (SRAM and flip-flop IMEM) clean; codec variants clean |
| L4 protocols | Firmware from `sw/firmware` loaded over the real SPI bridge, against the bus models above; two protocols at once with random host traffic, including both ends of an SPI and an I2C bus on one chip, two I2C controllers racing (arbitration), and a UART-to-SPI bridge with the host idle; a logic analyzer whose time stamps match the bench to the cycle; I2C with two-cycle spikes (54 ns at 27 ns) on SDA/SCL (PIN_FILT on: exact; off: fails); reset in the middle of a transfer, then reload | `test/test.py`, `test_pairs.py`, `test_reset.py` | 30 baseline cases; four need the codec and are exercised on the codec builds |
| L4 SPI modes | Both SPI roles in modes 0–3 against `cocotbext-spi` at 27 ns | `test/test_spi_modes.py` | 8/8 on both flip-flop and SRAM+CODEC1 RTL |
| L4 UART-to-SPI bridge | 32 bytes per SPI mode at 27 ns, monitored for host SPI traffic during the transfer | `test/test_pairs.py`, `test/test_uart_spi_bridge.py` | 4/4 on both RTL builds, 0 host frames per mode ([measurements](tests.md#uart-to-spi-bridge-and-usb-deadline)) |
| L4 USB deadline boundary | Adjacent timer settings at 27 ns, with FIFO service over the hardware host SPI interface in simulation | `test/test_usb_turnaround.py` | 2/2 on submitted RTL ([measurements](tests.md#one-timer-tick-across-the-usb-deadline)) |
| C coverage, mutation | Verilator coverage; 40 source mutants | `test/coverage`, `test/mutation` | 78.9 % lines/branches; 28/37 mutants killed, 28/29 that can fail (section below) |
| L5 gate level | `test/test.py` on the hardened netlist | `gds` workflow (`gl_test`) | pass |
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
make -C test                                                # L4: test.py, test_pairs, test_reset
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

## 23 ns clock (43.478 MHz)

The first 23 ns layout passed setup but left only 0.086 ns of hold slack
on the virtual pin 23 readback path. One noninverting buffer before the
readback AND gate raised worst-case hold to 0.1143 ns. The setup changes
strengthened a NAND and NOR pair in the instruction decoder and one FIFO driver.

Commit `42a8a13` produced the same extracted slacks in
[run 51043656118](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51043656118)
and [run 51058739641](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51058739641).
Setup reached +0.5780 ns and hold reached +0.1143 ns, with zero total negative
slack. Hold clears the 0.1 ns target by just 14.3 ps. The slow corner still
has 215 fanout, 101 slew and 8 capacitance violations. Both runs passed all
10 prechecks and 30 functional gate tests. The gate tests check behavior.
The extracted timing reports supply the slack measurements.

Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=23` for the RTL suite.
For the USB deadline tests, add `COCOTB_TEST_MODULES=test_usb_target`.
Run `bash tools/timing/report.sh /path/to/GDS_logs` on each downloaded
artifact to compare the extracted results.

## 45 MHz with shorter instruction paths

The 45 MHz build uses a 22.222 ns constraint, rounded down to a whole
picosecond. It buffers six distant decode loads and connects four branches
to earlier points on their instruction buffer trees. Each change checks
that the intervening cells are noninverting buffers. The RTL is unchanged.

Commit `237459b` reached +0.5592 ns setup and +0.1143 ns hold in
[run 51146829391](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51146829391)
and [run 51161850009](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51161850009).
Both reported zero total negative slack. The slow corner still has 220
fanout, 100 slew and 5 capacitance violations. Each build passed 10 prechecks
and 30 functional gate tests. The extracted reports supply the timing results.

Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=22.222` for the chip suite.
Add `COCOTB_TEST_MODULES=test_usb_target` to check the USB low-speed
turnaround boundary at 225 and 226 clocks. The I²C glitch test gives each
exchange 2 ms. A timeout fails a filtered transfer and counts as a broken
transfer in the unfiltered control. All three seeds run in each mode.

Use `bash tools/timing/report.sh /path/to/GDS_logs` on both artifacts.
At 22 ns the same design had only +0.3372 ns setup, below the +0.5 ns target.

## 46 MHz with a shorter path to the FIFO

Commit `b6b4311` passed [run 51244626258](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51244626258)
and [run 51261420146](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51261420146).
Each run passed precheck and all 30 functional gate tests at 21.738 ns,
a slightly tighter constraint than the nominal 46 MHz period.

The layout reuses nearby instruction buffers and isolates twelve distant
loads on five drivers. One branch that feeds an XNOR crossed five buffers
between points about 15 µm apart. Connecting it to the earlier buffer
removed the detour without changing the RTL.

Both runs measured +0.8107 ns setup and +0.1139 ns hold with zero total
negative slack. Hold clears the target by 13.9 ps. Slow-corner fanout,
slew and capacitance violations remain at 225, 100 and 4. The 45 MHz
fallback has five fewer fanout violations and one more capacitance violation.

Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=21.738` to repeat the RTL
tests. Add `COCOTB_TEST_MODULES=test_usb_target` for the USB low-speed
turnaround test. At this period 230 clocks fit within 5 µs and 231 do not.
Use `bash tools/timing/report.sh /path/to/GDS_logs` for extracted timing.

## 47 MHz on the first passing 48 MHz layout

The 20.832 ns run on `6eb9747` passed the flow with +0.2719 ns setup,
below the +0.500 ns target. Changing the constraint to 21.276 ns added
0.444 ns of setup slack. No RTL or physical design script changed.

Commit `6e8109b` passed [run 51557133249](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51557133249)
and [run 51566292108](https://github.com/shadow30812/tt-pex-jsc/actions/runs/51566292108).
Each measured +0.7159 ns setup and +0.1140 ns hold with zero total negative
slack. Both passed 10 prechecks and 30 functional gate tests. The slow
corner still has 214 fanout, 92 slew and 4 capacitance violations.

Run `make -C test SRAM=yes CODEC1=yes PEX_CLK_NS=21.276` for the RTL suite.
Add `COCOTB_TEST_MODULES=test_usb_target` to check the USB low-speed
turnaround boundary at 235 and 236 clocks. Use
`bash tools/timing/report.sh /path/to/GDS_logs` for extracted timing.
