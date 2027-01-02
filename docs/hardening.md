# Hardening

[Version 1.15](v1.15.md) preserves the M6 physical inputs. The historical measurements below retain their original revisions. Verify the exact judging SHA against the GDS run in the release qualification manifest.

[SRAM characterization limits](submission-audit.md#what-the-timing-margins-cover) affect how much confidence to place in the reported slack.

[The electrical screen](../tools/timing/campaign.md#28-december-2026--electrical-checks-on-the-frozen-route) evaluated stronger drivers with the original wire capacitances. The M6 route below is a separate build.

## 50 MHz release

[Main run 52710053354](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52710053354) built the M6 layout from `b9ff933`. All 10 prechecks, 30 baseline gate tests and 25 Ethernet tests passed. The netlist, LEF, 24 timing metrics and slow-corner pin report matched the two independent builds. The GDS and nominal SPEF also matched after removing timestamps.

[M6](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52675487342) and its [independent repeat](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52684221896) use revision `f92f4a9` at 50 MHz (20 ns). Both runs measured +1.1551 ns setup and +0.1139 ns hold. The 51-family catalogue includes earlier evidence on the archived v1.9 netlist. Each report identifies the layout it used.

M6 inherits the M3 buffer changes, strengthens selected drivers and adds one antenna diode near `_39450_/A1`. The last antenna report caught a Metal3 violation on both M5 builds despite green CI. Both M6 builds clear it. The longest setup path starts at engine 0 SRAM bit 12 and ends at `_46756_/D`. The [campaign](../tools/timing/campaign.md) records each physical change. The RTL, clock, process and tool versions stayed fixed.

| Corner | Setup ns | Hold ns | Setup and hold TNS | Fanout | Slew | Capacitance |
|---|---:|---:|---:|---:|---:|---:|
| Slow | +1.1551 | +0.6222 | 0 | 211 | 41 | 5 |
| Typical | +8.2696 | +0.2964 | 0 | 211 | 4 | 5 |
| Fast | +12.3694 | +0.1139 | 0 | 211 | 0 | 5 |

M6 uses 30,391 standard cells covering 384,655 µm². Utilisation is 34.36% and estimated power is 7.002 mW. Routing DRC, LVS and final antenna counts are zero. Both builds passed 10 prechecks, 30 gate cases at 50 MHz and 25 Ethernet cases at 40 MHz. Their netlists and LEFs match byte for byte. Their GDS and SPEF match after timestamp removal.

### Which nets account for the warnings?

The [pin audit](../tools/timing/m6-electrical.tsv) maps 257 slow-corner warnings to 241 nets. Of 211 fanout reports, 130 refer to clocks. Each remaining net has at most eight functional loads when antenna pins are counted separately. Diodes still contribute electrical load. The 41 slew reports span 25 nets.

The [previous M3 build](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52607604182) had +0.824000 ns setup and +0.114207 ns hold. M6 gains 331 ps of setup and gives up 0.345 ps of hold. Slow warnings fell from 320 to 257, but capacitance violations rose from three to five. Four SRAM outputs exceed 0.064 pF. Wire alone exceeds that limit on engine 0 bits 10 and 11 and engine 1 bit 15. Engine 1 bit 5 reaches 0.064273 pF including pin loads. Register `_46875_/Q` reaches 0.300154 pF against a 0.300000 pF limit.

Reproduce from the M6 GDS_logs artifact with `python3 tools/timing/check_route.py GDS_logs.zip`. After extraction, run `python3 tools/timing/electrical.py GDS_logs/runs/wokwi electrical.tsv`. The [gate and delay results](verification.md) identify their layouts.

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

| Extracted corner | Setup (ns) | Hold (ns) | Setup and hold TNS (ns) |
|---|---:|---:|---:|
| Slow, 1.08 V, 125 °C | +0.7745 | +0.6215 | 0 |
| Typical, 1.20 V, 25 °C | +8.3196 | +0.2960 | 0 |
| Fast, 1.32 V, −40 °C | +12.6926 | +0.1136 | 0 |

The design uses 30,404 standard cells covering 384,089 µm², with 34.31% utilisation
and 6.724 mW estimated power. Routing DRC, LVS and antenna checks passed.
The slow corner still reports 222 fanout, 88 slew and 5 capacitance violations.
The fast and typical corners each have five capacitance violations. The previous layout had 230 fanout, 78 slew and four capacitance violations at the slow corner.

The pinned LibreLane 3.1.0.dev4 build uses IHP SG13CMOS5L revision
`89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`. The drive plugin loads the
NOR sizing and readback scripts. The latter adds hold delay and buffers
remote loads, with topology checks before reconnecting pins.
In the preceding build, two FIFO buffers moved setup from −0.0637 to +0.4855 ns. A later bit 12
retap exposed a different critical path and was discarded. To reproduce the
numbers, download GDS_logs from the first run and use
`bash tools/timing/report.sh /path/to/GDS_logs`. The slow path is in
`runs/wokwi/58-openroad-stapostpnr/nom_slow_1p08V_125C/max.rpt`.

## Original 37 MHz release and design history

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
| 40 MHz (FF), 37 MHz (SRAM) | 50 MHz | 20 ns failed setup by 1.40 ns. This initial build used 27 ns. Every protocol divider is set from `f_clk`, so firmware does not change | A few MHz of headroom lost |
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
