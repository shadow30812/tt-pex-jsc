# Hardening

| File | What |
|---|---|
| `.github/workflows/gds.yaml` | Tiny Tapeout's flow: `gds` (LibreLane, RTL to GDS), then `precheck`, `gl_test`, `viewer` |
| `src/config.json` | LibreLane settings: clock period, density, hold margins, macros, routing obstructions |
| `info.yaml` | Tile size (8x4), top module, `clock_hz`, the source list |
| `test/Makefile` | `GATES=yes` runs the chip tests on the hardened netlist (what `gl_test` does) |

The submitted layout uses an SRAM macro for each engine's instruction memory and puts the line codec in
engine 1 only (`PEX_CODEC1`). The run history below says what each attempt taught; [sram.md](sram.md)
has the SRAM runs in detail and [codec.md](codec.md) the codec ones.

---

## Run history

| Run | Build | Result | What it taught |
|---|---|---|---|
| 46172624364 | FF, 64 words, 20 ns (50 MHz) | Failed after ~4.5 h: setup WNS −1.40 ns, slow corner | 50 MHz is too fast for decode in the slow corner. Commit 4fd2f11: 25 ns (40 MHz) |
| 46300243517 | FF, 64 words, 25 ns | Cancelled at GitHub's 6 h limit, still in detailed routing | Timing is fine, but the FF IMEM's congestion makes the job too long |
| 46358142621 (`exp-density`) | FF, 64 words, density 50 % | Failed after 3 h 47 min: hold, fast corner | Spreading cells out made routing faster but the wires longer, and the hold fix could not keep up. Dropped |
| **46358146502 (`exp-imem32`)** | FF, **32** words, 25 ns | **Green** in 3 h 53 min: gds, precheck, gl_test (viewer failed: Pages was not enabled yet) | Proof that the rest of the chip hardens cleanly. Not merged: the spec says 64 words, and lockstep assumes 64 |
| 46371347055 (`sram-gds`) | SRAM macro, 64 words, 25 ns | Failed after **2 h 45 min**: 4 Metal4 shorts, setup −0.64 ns (slow corner). LVS, antenna and IR drop pass | The macro removes the congestion. Both failures are fixed in commit e1031b0 ([sram.md](sram.md)) |
| 46399120782 - 46500860635 | SRAM, 64 words, 27 ns | Four runs: a trapped net, then Metal3 congestion; green at placement density 30 | [sram.md](sram.md) |
| 46534493592, 46534501119 | SRAM + codec in both engines | Failed: Metal3 overflow, 24-44 routing DRC | The codec has to shrink ([codec.md](codec.md)) |
| **46576076682** | SRAM + codec in engine 1, macros in the corners, density 35 | **Green**: setup +1.43 ns, hold +0.109 ns | The submitted layout |
| **46674715183** | Same layout, final test set | **Green** in 70 min: gds, precheck, gl_test, viewer | |
| 46852384467 | Same layout, CAN and Manchester chip tests added | **Green**: gds, precheck, gl_test 30/30 | First 30-case gate-level run |

Use the [submitted layout run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/46576076682)
and [submission release](https://github.com/shadow30812/tt-pex-jsc/releases/tag/v1.2-submission) for the archived evidence.
See [GDS workflow runs](https://github.com/shadow30812/tt-pex-jsc/actions/workflows/gds.yaml) for the current CI status.

### The submitted layout in numbers (run 46674715183, `final/metrics.json`)

| Metric | Value |
|---|---|
| Die (8x4 tiles) | 1 225 260 µm² |
| Standard-cell area | 374 088 µm² (utilisation 33.5 %) |
| Standard cells | 30 285, including 491 hold buffers |
| Flops | 1 800 (the IMEMs are in the two SRAM macros) |
| Clock | 27 ns (37 MHz) |
| Setup WNS (slow corner) | +1.43 ns |
| Hold WNS | +0.109 ns |
| Power (typical) | 5.2 mW |
| Routing DRC / antenna / LVS | 0 / 0 / 0 errors |

For comparison, the 32-word flip-flop build (`exp-imem32`): 510 487 µm² of cells (42.3 %),
38 266 cells with 2 768 hold buffers, 2 784 flops, 8.3 mW, and 3 h 53 min to harden.

### Why the SRAM build hardens in an hour

Almost all of a run's time is detailed routing. The 64-word flip-flop build started with about
49 000 routing violations and needed about 75 repair rounds (190 min, then the job limit). The
SRAM build starts at about 26 000 and needs about 25 (41 min). Runs that take several hours are
nearly always ones that end up failing.

---

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Harden in GitHub Actions only | Run LibreLane locally | That is what Tiny Tapeout checks, and the laptop has too little RAM for this flow next to everything else | ~1h (SRAM) to 6h+ (FF) per attempt, one per push |
| 8x4 tiles | Smaller | Two engines with 64-word IMEMs, CRC and host SPI need it; utilisation is 42 % even at 32 words | The largest Tiny Tapeout size |
| 40 MHz (FF), 37 MHz (SRAM) | 50 MHz | 20 ns failed setup by 1.40 ns. The SRAM's 5.29 ns clock-to-out needs 27 ns. Every protocol divider is set from `f_clk`, so firmware does not change | A few MHz of headroom lost |
| SRAM macro for the IMEM | FF IMEM at 32 words; density tweaks | Keeps the spec's 64 words and cuts routing to under 3 h ([sram.md](sram.md)) | A power plugin and a routing obstruction |
| Keep the FF build buildable | Delete it | The fallback if the SRAM build had failed (`configs/config_ff.json`) | Two configs to keep tested |
| Harden only when chip inputs change | Let every push harden | Branch pushes trigger `gds` for changes under `src/`, `test/` or `macro/`, or to `info.yaml`, `docs/info.md`, root-level Python files or the GDS workflow itself | Nothing |

## Reproduce

Push to a branch and watch the run:

```bash
gh run list --repo shadow30812/tt-pex-jsc --workflow gds -L 5
gh run watch <run-id> --repo shadow30812/tt-pex-jsc
gh run download <run-id> --repo shadow30812/tt-pex-jsc -n GDS_logs -D gds_logs
```

In `GDS_logs`, `runs/wokwi/final/metrics.json` has every number in the table above
(search it for `area`, `setup__ws`, `hold__ws`, `power__total`, `drc`, `lvs`). When a step fails, its
directory (`NN-openroad-*`) holds the log and reports.

Gate-level test locally, on the netlist from the `gds` artifact. This needs the IHP PDK's
cell models under `$PDK_ROOT/ihp-sg13cmos5l`, which CI has and the local setup in [setup.md](setup.md) does not:

```bash
. ./env.sh
cd test && cp <artifact>/tt_um_shadow30812_pex.v gate_level_netlist.v
make GATES=yes PDK_ROOT=<path to the PDKs>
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
