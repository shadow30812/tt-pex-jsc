# 06 Hardening

| File | What |
|---|---|
| `.github/workflows/gds.yaml` | Tiny Tapeout's flow: `gds` (LibreLane, RTL to GDS), then `precheck`, `gl_test`, `viewer` |
| `src/config.json` | LibreLane settings: clock period, density, hold margins, macros, routing obstructions |
| `info.yaml` | Tile size (8x4), top module, `clock_hz`, the source list |
| `test/Makefile` | `GATES=yes` runs the chip tests on the hardened netlist (what `gl_test` does) |

State: the flip-flop build is green at 32 IMEM words (not the spec size). The 64-word
build with the SRAM macro is being hardened on branch `sram-gds` (page 08). The run history
below says what each attempt taught.

---

## Theory

### What hardening is

"Hardening" turns RTL into a layout that can be manufactured. LibreLane (the successor
of OpenLane) runs the steps in order. The Tiny Tapeout GitHub Action wraps it:

1. **Synthesis** (Yosys): RTL to a netlist of IHP standard cells (`sg13cmos5l_*`).
2. **Floorplan**: the die is fixed by the tile count (8x4 tiles is 1225 260 µm² here).
   The I/O pins sit where Tiny Tapeout says, and the power stripes are laid out.
3. **Placement** (OpenROAD): cells spread to `PL_TARGET_DENSITY_PCT`, then legalised.
4. **Clock tree synthesis** (CTS): buffers so that the clock reaches every flop at
   nearly the same time.
5. **Global, then detailed routing**: real wires on Metal1 to Metal5, with no shorts and no
   spacing errors. On a congested design this is the slowest step by far.
6. **Signoff**: static timing (STA) in three corners, DRC, LVS (layout equals netlist),
   antenna check, IR drop.

The other jobs need the `gds` job's output. `precheck` runs Tiny Tapeout's own DRC and
format checks. `gl_test` reruns the cocotb chip tests on the hardened netlist. `viewer`
publishes a 3D view to GitHub Pages.

### Timing words used below

- **Setup slack** (WNS, worst negative slack): how much earlier than needed the slowest path
  arrives before the next clock edge. Negative means the clock is too fast for that path.
- **Hold slack**: how much later than needed the fastest path arrives after the edge.
  Negative means data races through two flops in one cycle. A slower clock does not fix
  this; the router adds delay buffers ("hold buffers").
- **Corners**: the same netlist timed at slow (1.08 V, 125 °C), typical and fast
  (1.32 V, −40 °C) transistors. Setup fails first in the slow corner, hold in the fast one.

### Why routing time matters here

GitHub ends any job at 6 hours. Detailed routing works on the regions where too many
wires want the same tracks. The flip-flop IMEM is 2 x 1024 flops plus two 64-to-1 read
multiplexers 16 bits wide. That is about half the chip's flops and most of its wiring
congestion. At 64 words, detailed routing alone took 3 to 4.5 hours.

---

## Run history

| Run | Build | Result | What it taught |
|---|---|---|---|
| 46172624364 | FF, 64 words, 20 ns (50 MHz) | Failed after ~4.5 h: setup WNS −1.40 ns, slow corner | 50 MHz is too fast for decode in the slow corner. Commit 4fd2f11: 25 ns (40 MHz) |
| 46300243517 | FF, 64 words, 25 ns | Cancelled at GitHub's 6 h limit, still in detailed routing | Timing is fine, but the FF IMEM's congestion makes the job too long |
| 46358142621 (`exp-density`) | FF, 64 words, density 50 % | Failed after 3 h 47 min: hold, fast corner | Spreading cells out made routing faster but the wires longer, and the hold fix could not keep up. Dropped |
| **46358146502 (`exp-imem32`)** | FF, **32** words, 25 ns | **Green** in 3 h 53 min: gds, precheck, gl_test (viewer failed: Pages was not enabled yet) | Proof that the rest of the chip hardens cleanly. Not merged: the spec says 64 words, and lockstep assumes 64 |
| 46371347055 (`sram-gds`) | SRAM macro, 64 words, 25 ns | Failed after **2 h 45 min**: 4 Metal4 shorts, setup −0.64 ns (slow corner). LVS, antenna and IR drop pass | The macro removes the congestion. Both failures are fixed in commit e1031b0 (page 08) |
| 46399120782 (`sram-gds`) | SRAM, 64 words, 27 ns, Metal4 obstruction | running | |

### The green build in numbers (`exp-imem32`, `final/metrics.json`)

| Metric | Value |
|---|---|
| Die (8x4 tiles) | 1 225 260 µm² |
| Standard-cell area | 510 487 µm² (utilisation 42.3 %) |
| Standard cells | 38 266, including 2 768 hold buffers |
| Flops | 2 784 |
| Setup WNS (slow corner) | +3.15 ns at 25 ns |
| Hold WNS | +0.11 ns |
| Power (typical) | 8.3 mW |
| DRC / antenna / LVS | 0 / 0 / pass |

These numbers are for 32 words. The SRAM build replaces 2 x 1024 IMEM flops and their read
multiplexers with two macros. Its numbers go here once it is green.

---

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Harden in GitHub Actions only | Run LibreLane locally | That is what Tiny Tapeout checks, and the laptop has 13 GB of RAM, too little for this flow next to everything else | ~3–6 h per attempt, one attempt per push |
| 8x4 tiles | Smaller | Two engines with 64-word IMEMs, CRC and host SPI need it; utilisation is 42 % even at 32 words | The largest Tiny Tapeout size |
| 40 MHz (FF), 37 MHz (SRAM) | 50 MHz | 20 ns failed setup by 1.40 ns. The SRAM's 5.29 ns clock-to-out needs 27 ns. Every protocol divider is set from `f_clk`, so firmware does not change | A few MHz of headroom lost |
| SRAM macro for the IMEM | FF IMEM at 32 words; density tweaks | Keeps the spec's 64 words and cuts routing to under 3 h (page 08) | A power plugin and a routing obstruction |
| Keep the FF build buildable | Delete it | It is the fallback if the SRAM build cannot be made green | Two configs to keep tested |
| Cancel duplicate `gds` runs on `main` | Let every push harden | A docs push would otherwise start another 6 h FF job; docs commits use `[skip ci]` | Nothing |

## Reproduce

Push to a branch and watch the run:

```bash
gh run list --repo shadow30812/tt-pex-jsc --workflow gds -L 5
gh run watch <run-id> --repo shadow30812/tt-pex-jsc
gh run download <run-id> --repo shadow30812/tt-pex-jsc -n GDS_logs -D gds_logs
```

In `GDS_logs`, `runs/wokwi/final/metrics.json` has every number in the table above
(search it for `area`, `setup__ws`, `hold__ws`, `power__total`, `drc`, `lvs`). When a step fails, its
directory (`NN-openroad-*`) holds the log and reports. [Recipe D in 09](09_handoff.md)
lists where to look for each kind of failure.

Gate-level test locally, on the netlist from the `gds` artifact. This needs the IHP PDK's
cell models under `$PDK_ROOT/ihp-sg13cmos5l`, which CI has and the laptop setup in 01 does not:

```bash
. ./env.sh
cd test && cp <artifact>/tt_um_shadow30812_pex.v gate_level_netlist.v
make GATES=yes PDK_ROOT=<path to the PDKs>
```

## Next

When run 46399120782 is green, add its metrics above and to the README, and merge
`sram-gds` into `main` ([09](09_handoff.md), item 7). If it fails, read the step that
failed (recipe D) and fix it on `sram-gds`. `exp-imem32` stays as the last-resort fallback.
