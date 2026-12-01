# Reading the reports
<!-- summary: A guided tour of every report PEX produces, with real excerpts from the green WS2812 layout run and the local test suites: where each file is, which lines matter, what a good and a bad result look like, and which warnings are safe to ignore and why. -->

The earlier chapters explain what each check *means*. This one explains how to *read its
output*. Every excerpt here is real: the hardening reports come from the green `gds` run that
added the WS2812 firmware (snapshot `green-main-ws2812`, chapter 16), and the test outputs come
from the local suites. The numbers will move a little from run to run. How you read them does not
change.

A flow run writes thousands of lines, and almost all of them are information. The skill is to know
the **dozen lines that decide pass or fail**, and to recognise the warnings that look alarming but
are expected.

## Where the files are

Download the `gds` run's artifacts from GitHub (chapter 16) or open a snapshot folder. The
hardening flow (LibreLane, chapter 6) writes one numbered folder per step:

```
runs/wokwi/
  01-verilator-lint/          06-yosys-synthesis/        21-openroad-generatepdn/
  40-openroad-globalrouting/  45-openroad-detailedrouting/
  47-openroad-checkantennas-1/  56-openroad-stapostpnr/  57-openroad-irdropreport/
  65-netgen-lvs/  67..70-checker-*/  71-misc-reportmanufacturability/
  final/metrics.csv           flow.log   warning.log   error.log
```

The number is the order the step ran in, so a lower number is earlier in the flow. Each folder has
the tool's full log (`*.log`), a `reports/` subfolder for some steps, and `state_out.json` with the
step's metrics.

| File | What it is | Read it when |
|---|---|---|
| `flow.log` | One line per step, plus each checker's verdict | First, always |
| `warning.log` | Every warning from every step (1073 lines here) | Scan by type, not line by line |
| `error.log` | Every error (2 lines here, both expected) | Always; every line must be explained |
| `final/metrics.csv` | About 200 numbers that summarise the whole run | To compare two runs |

> **Try it** Count the warnings by type instead of reading them one by one:
> `cut -c1-80 warning.log | sort | uniq -c | sort -rn | head`. Here 1001 of the 1073 lines are one
> message (`PSM-0038`, explained below), so one explanation covers 93 % of the file.

## The one-page answer: metrics.csv

`final/metrics.csv` has one `name,value` pair per line. These are the lines to check first:

```
timing__setup__ws,1.4289689835874615
timing__hold__ws,0.10877127284519861
timing__setup_vio__count,0
timing__hold_vio__count,0
route__drc_errors,0
antenna__violating__nets,0
design__lvs_error__count,0
design__instance__utilization,0.33486
power__total,0.005172891542315483
ir__drop__worst,0.000135
design__max_slew_violation__count,131
design__max_cap_violation__count,46
```

How to read them:

- **`ws` is worst slack** in nanoseconds, the smallest margin over all paths and corners. A
  positive value means the timing check passed. Setup has 1.43 ns to spare, hold 0.11 ns.
- The **counts** of setup and hold violations, routing DRC errors, antenna nets and LVS errors must
  all be **0**.
- **Utilization 0.335** means a third of the core area is cells. The rest is routing space and
  filler.
- **Power** is 5.2 mW at the typical corner, and the worst IR drop is 0.135 mV (unit: volts).
- **Max slew and max cap counts are not zero**, and the run is still green. This is the first
  thing that worries new readers. The STA section below explains why it is acceptable here.

> **Note** The names follow `area__subarea__metric`, with double underscores between levels. A
> suffix such as `__corner:nom_slow_1p08V_125C` gives the same metric for one corner. The
> unsuffixed line is the worst over all corners.

## Lint (step 01)

`flow.log` reports `36 Lint warnings found.` The log shows which kind they are:

```
%Warning-PINCONNECTEMPTY: src/tt_um_shadow30812_pex.v:112:28: Instance pin connected by name
with empty reference: 'x_ID_we'
  112 |       .x_ID_rd(16'h5045), .x_ID_we(), .x_ID_re(),
```

All 36 are `PINCONNECTEMPTY`: an output written as `.pin()` on purpose. The ID register is
read-only, so its write-strobe output goes nowhere. This warning is harmless.

**Errors** in this step stop the flow: syntax errors, a **latch** (`LINTER_ERROR_ON_LATCH` is on),
or a multiply-driven signal.

> **Pitfall** Read each new lint warning *type* once. `WIDTH` (a value truncated or extended
> silently) and `UNOPTFLAT` (a combinational loop) can be real bugs. The chip tests may pass
> anyway, because the simulator picks one behaviour and silicon may do another.

## Synthesis (step 06)

`06-yosys-synthesis/reports/` holds three reports worth opening.

**`stat.rpt`** lists the cells by type, then the total:

```
     2529 1.84E+04   sg13cmos5l_nor2_1
     1970 1.79E+04   sg13cmos5l_o21ai_1
     1803 1.31E+04   sg13cmos5l_tiehi
   Area for cell type \RM_IHPSG13_1P_64x16_c2 is unknown!
   Chip area for module '\tt_um_shadow30812_pex': 320996.541600
```

The columns are count, area in µm² and cell name. The SRAM macros show as "unknown" area because
a macro is a black box to Yosys. Their area appears only after placement.

There is also a `post_dff.rpt` with a much smaller area (88,180 µm²). It is a snapshot taken
partway through synthesis, when only the flip-flops had been mapped to real cells. Use it as a
flip-flop count, not as the chip's area.

**`chk.rpt`** must end with `Found and reported 0 problems.` A problem here is an undriven wire or
a combinational loop.

**`latch.rpt`** must contain only lines that start with `No latch inferred for signal`. One line
starting with `Latch inferred` means an `always @(*)` block missed an assignment on some path
(chapter 3).

> **In PEX** Comparing `stat.rpt` totals between two runs shows what a feature cost in cells
> before it is placed. Use the same build variant for both runs, because the SRAM and flip-flop
> builds differ by thousands of flip-flops.

## Power grid (step 21): the error that is not one

`error.log` contains exactly this:

```
[PSM-0069] Check connectivity failed on VPWR.
[PSM-0069] Check connectivity failed on VGND.
```

`warning.log` adds about 1000 lines like this one:

```
[PSM-0038] Unconnected shape on net VPWR at (2.880um, 82.940um) - (1721.280um, 83.380um), layer: Metal1.
```

`flow.log` then says:

```
1093027 power grid violations (as reported by OpenROAD PSM- you may ignore these if LVS passes) found.
```

The cause is the order of the steps. Step 21 builds the power grid inside the tile and checks it
immediately. The connection from the tile's grid to Tiny Tapeout's power stripes is only added by
step 22 (`project-extendpowerstripes`). So at step 21 every Metal1 rail really is floating. That
1720 µm-long shape is one full row rail.

Two later reports prove the grid is fine in the end. The IR drop step (57) prints
`All shapes on net VPWR are connected.`, and LVS passes, which it could not do with a floating
supply.

> **Pitfall** "Expected" has to be proven again on every run. Here the proof is that every snapshot
> has exactly these two lines in `error.log`, and LVS and IR drop say "connected". A *third* line
> in `error.log` would be new and must be read.

## Static timing (step 56)

Post-route STA (chapter 4) runs at three corners:

| Corner | Process | Supply | Temperature |
|---|---|---|---|
| `nom_slow_1p08V_125C` | slow transistors | 1.08 V | 125 °C |
| `nom_typ_1p20V_25C` | typical | 1.20 V | 25 °C |
| `nom_fast_1p32V_m40C` | fast | 1.32 V | -40 °C |

### summary.rpt

Start with the summary table. It is drawn in box characters, too wide for this page. Here are its
main columns (WS and TNS in ns):

| Corner | Hold WS | Hold TNS | Hold Vio | Setup WS | Setup TNS | Setup Vio | Max Cap | Max Slew |
|---|---|---|---|---|---|---|---|---|
| Overall | 0.1088 | 0 | 0 | 1.4290 | 0 | 0 | 46 | 131 |
| fast, 1.32 V, -40 °C | 0.1088 | 0 | 0 | 16.7225 | 0 | 0 | 46 | 7 |
| slow, 1.08 V, 125 °C | 0.6086 | 0 | 0 | 1.4290 | 0 | 0 | 44 | 131 |
| typ, 1.20 V, 25 °C | 0.2883 | 0 | 0 | 11.0139 | 0 | 0 | 44 | 15 |

Read it like this:

- **Setup is worst at the slow corner** (1.43 ns), because slow transistors make long paths
  longer.
- **Hold is worst at the fast corner** (0.109 ns), because fast transistors make short paths
  shorter. This pattern is normal. If the two were swapped, the corners would be mislabelled.
- **WS** is worst slack. **TNS** (total negative slack) is the sum over all failing paths. It is 0
  whenever nothing fails. **Vio** is the number of failing endpoints.
- "Reg to reg" columns (left out here) repeat the figures for paths between two flip-flops only.
  They match the overall figures, so the worst paths are internal, not at the pads.

### max.rpt: one setup path, line by line

`nom_slow_1p08V_125C/max.rpt` shows the worst path in full. The header says where it starts and
ends:

```
Startpoint: g_eng[1].u_eng.u_imem.g_sram.u_sram (rising edge-triggered flip-flop clocked by clk)
Endpoint: _47110_ (rising edge-triggered flip-flop clocked by clk)
Path Type: max
```

Each line has the columns **Fanout, Cap (pF), Slew (ns), Delay (ns), Time (ns), Description**.
Time is the running total. The direction marker is `^` for a rising signal and `v` for falling.
The path has three parts.

**1. The launch clock.** The `clk` pad arrives at 0.20 ns, goes through five `delaybuf` and two
`clkbuf` stages, and reaches the SRAM's clock pin at 1.23 ns:

```
                      0.126207    0.017996    1.229852 ^ ..u_sram/A_CLK (RM_IHPSG13_1P_64x16_c2)
     1    0.005232    0.068954    5.297229    6.527081 ^ ..u_sram/A_DOUT[1] (RM_IHPSG13_1P_64x16_c2)
```

The second line is the **SRAM's clock-to-output time: 5.30 ns**, a fifth of the clock period,
read from the macro's Liberty timing view (chapter 8). A flip-flop's clock-to-output is a few
tenths of a nanosecond, so in the SRAM build the worst path starts at the macro.

**2. The data path.** The instruction bit then fans out through a chain of buffers. One stage
reads:

```
     8    0.128147    0.811119    0.718822   10.698215 ^ fanout1224/X (sg13cmos5l_buf_1)
```

A `buf_1` (the weakest buffer) drives 8 loads and 0.128 pF, so its output edge takes 0.81 ns. The
total data arrival is 26.34 ns.

**3. The capture clock and the verdict.**

```
                      0.090374    0.004100   28.254959 ^ _47110_/CLK (sg13cmos5l_dfrbpq_1)
                                 -0.250000   28.004959   clock uncertainty
                                 -0.240148   27.764812   library setup time
                                             27.764812   data required time
                                            -26.335842   data arrival time
                                              1.428969   slack (MET)
```

The next clock edge comes at 27 ns (the clock period, `CLOCK_PERIOD 27`). It reaches the
capturing flip-flop 1.25 ns later, at 28.25 ns. From that, subtract:

- 0.25 ns of **uncertainty** (jitter and margin);
- the flip-flop's 0.24 ns **setup time**.

That leaves **27.76 ns required**, against **26.34 ns arrival**, so the slack is 1.43 ns:
`MET`. Two clock trees with almost the same latency (1.23 ns and 1.25 ns) mean little **skew**,
which is what clock tree synthesis aims for (chapter 6).

> **Note** `max.rpt` can also contain checks with `library recovery time` instead of `library
> setup time`. That is the **reset release** path: the asynchronous reset must be removed a
> recovery time before the clock edge, just as data has a setup time. In PEX it has 22 ns of
> slack, because the reset synchroniser (chapter 5) releases it from a flip-flop.

### min.rpt: hold

`nom_fast_1p32V_m40C/min.rpt` has the same layout, with hold in place of setup. Its first verdict
is `0.108771 slack (MET)`: the data changes 0.11 ns *later* than the capturing flip-flop's hold
time requires. Hold does not depend on the clock period, so slowing the clock never fixes a hold
violation. Only delay cells fix it, and the flow's resizer adds them.

### checks.rpt: slew, cap and fanout

The slew and cap counts in `metrics.csv` come from `checks.rpt`. At the slow corner it lists them
worst first:

```
max slew
Pin                                        Limit        Slew       Slack
ANTENNA_3/A                             2.507400    4.048779   -1.541380 (VIOLATED)
_47814_/D                               2.507400    4.048779   -1.541379 (VIOLATED)
_30764_/Y                               2.507400    4.048043   -1.540643 (VIOLATED)
...
max slew violation count 131
max fanout violation count 228
max cap violation count 44
```

The netlist (`final/pnl/*.pnl.v`) shows what this net is. `_30764_` is a `nor4_1`, a 4-input NOR
with four transistors in series in its pull-up, so its rising edge is slow. It drives `_47814_`,
the flip-flop behind the `uio_out[1]` pad, and an antenna diode `ANTENNA_3` that the router added
on that net.

The edge takes 4.0 ns where the library characterises cells up to 2.5 ns. This does **not** make
the run fail, for two reasons:

- the flow is configured to warn on slew and cap (`QUIT_ON_SLEW_VIOLATIONS` is not set), and Tiny
  Tapeout's precheck does not check them;
- the slow edge is already *inside* the timing above. The setup check uses the actual slew, and
  this path still meets timing with room to spare.

The real cost is accuracy. Beyond 2.5 ns the library extrapolates its tables, so delays on these
131 pins are less certain. A slow edge also burns more short-circuit power.

> **Pitfall** Check that the violations are not on the clock tree or on a critical path. A clock
> pin with a slow edge is a real risk: it adds skew that the tool has guessed. Here every listed
> pin is a data pin at a register or a diode, and the worst setup path has none of them.

## Routing (steps 40 and 45)

**Global routing** (step 40) ends with a congestion table in its log.

It begins `[INFO GRT-0096] Final congestion report:` and has these columns:

| Layer | Resource | Demand | Usage | Overflow (H / V / total) |
|---|---|---|---|---|
| Metal2 | 199559 | 119170 | 59.72 % | 0 / 0 / 0 |
| Metal3 | 252693 | 193932 | 76.75 % | 0 / 0 / 0 |
| Metal4 | 191947 | 39736 | 20.70 % | 0 / 0 / 0 |
| Total | 644199 | 352838 | 54.77 % | 0 / 0 / 0 |

- **Resource** is the number of routing tracks available on a layer.
- **Demand** is how many tracks the nets want.
- **Overflow** counts places where demand exceeded supply. It must be 0, or detailed routing will
  struggle.
- Usage near 80 % on one layer (Metal3 here) is the warning level. When a later change adds logic,
  that layer is where congestion will appear first (chapter 6).

**Detailed routing** (step 45) repairs its own violations over several passes. The log shows the
count after each one:

```
[INFO DRT-0199]   Number of violations = 80.
[INFO DRT-0199]   Number of violations = 81.
[INFO DRT-0199]   Number of violations = 0.
```

Only the **last** number counts. 80 in the middle is normal. The router's result file
`tt_um_shadow30812_pex.drc` is empty (0 bytes), and `route__drc_errors` is 0.

## Antennas (steps 41, 43, 47)

`47-openroad-checkantennas-1/reports/antenna_summary.rpt` is a table with headers and **no rows**.
An empty table is the pass. Each row would be a violating net, with the ratio found (Partial) and
the limit (Required). Step 43 repairs antennas by inserting diodes, which is where `ANTENNA_3`
above came from. Step 47 checks again after detailed routing.

## IR drop (step 57)

```
Net              : VPWR
Corner           : nom_typ_1p20V_25C
Total power      : 5.18e-03 W
Supply voltage   : 1.20e+00 V
Worstcase IR drop: 1.35e-04 V
Percentage drop  : 0.01 %
```

A drop of 0.01 % is negligible. The usual budget is a few percent (chapter 7). The warning
`'VSRC_LOC_FILES' was not given a value` means the tool assumed power enters at the tile's
stripes, not at the real pads. For a tile inside Tiny Tapeout's grid, that is the right model.

## LVS (step 65)

`65-netgen-lvs/reports/lvs.netgen.rpt` is long. Read its last lines:

```
Cell pin lists are equivalent.
Device classes tt_um_shadow30812_pex and tt_um_shadow30812_pex are equivalent.

Final result: Circuits match uniquely.
```

**"Circuits match uniquely"** is the pass. Above it, a two-column table pairs each pin of the
layout (left) with the netlist (right).

A failure says `Netlists do not match.` and lists unmatched nets and devices. The first mismatch
is usually the cause, and the rest follow from it. `flow.log` gives the checker's verdict:
`Check for LVS errors clear.`

## Manufacturability (step 71)

The last step collects the verdicts in `manufacturability.rpt`:

```
* Antenna
Passed ✅
* LVS
Passed ✅
* DRC
N/A
```

DRC says N/A because LibreLane leaves the full DRC to Tiny Tapeout's precheck, which runs KLayout
with the foundry's rule deck.

## Tiny Tapeout precheck

The `gds` workflow's precheck writes `precheck_reports/results.md`:

```
| KLayout pin label overlapping drawing | ✅ |
| KLayout SG13CMOS5L DRC | ✅ |
| KLayout zero area | ✅ |
| Pin check | ✅ |
| Boundary check | ✅ |
| Layer check | ✅ |
| Cell name check | ✅ |
| Analog pin check | ✅ |
| Verilog syntax check | ✅ |
```

Every row must be a tick. Each KLayout row also has an `.xml` report next to it, which lists every
violation with its coordinates. You can open it in KLayout over the GDS to see where it is. A
**pin** or **boundary** failure usually means the tile's outline or pin positions changed, which
happens when the tile size in `info.yaml` changes.

## Simulation tests (cocotb)

`make` in `test/` ends every run with a table:

```
** test_pairs.uart_full             PASS      656115.00           2.14     306172.91  **
** test_reset.reset_reload          PASS     1625125.00           7.16     226845.44  **
** TESTS=12 PASS=12 FAIL=0 SKIP=0            7538262.01          27.00     279189.23  **
```

The columns are test, result, simulated time (ns), real time (s), and the ratio of simulated ns
per real second.

- The ratio tells you how expensive a test is.
- **SKIP** is not a pass. In PEX a test skips when the build has no hardware for it. For example,
  `test_usb_dev` needs the codec in engine 1. Check that the skip count matches the build.
- For a failure, scroll up to the first `AssertionError`. PEX's assertions carry a message that
  says what was expected (`pop from an empty RX FIFO did not set err`).

The same run writes `results.xml` in JUnit format, which GitHub shows in the run summary. The
gate-level run's file starts with this:

```
<testsuite name="test" errors="0" failures="0" skipped="0" tests="9" time="128.742" ...>
```

There, `errors="0" failures="0"` is the verdict. Each `<testcase>` also records its `random_seed`,
so a failure can be replayed exactly.

## Lockstep and directed lockstep

The lockstep benches (chapter 11) log one closing line, for example:

```
directed: 160 retirements and 105 host reads compared over 160947 cycles
```

- A **retirement** is one instruction whose architectural state (PC, X, Y, ISR, OSR, flags) was
  compared with the golden model.
- A **host read** is a register read or RX pop whose value was compared.
- A mismatch stops the test at the first differing cycle and prints both values.

A small retirement count is a warning sign: the test may have spent its time waiting instead of
checking.

## Formal (SymbiYosys)

Each proof writes `formal/<task>/logfile.txt`. The last lines of a passing induction proof:

```
summary: engine_0 (smtbmc yices) returned pass for basecase
summary: engine_0 (smtbmc yices) returned pass for induction
summary: successful proof by k-induction.
DONE (PASS, rc=0)
```

A proof needs **both** halves to pass (chapter 13):

- the **basecase** shows no assertion fails in the first k cycles from reset;
- **induction** shows that k good cycles in a row always lead to another good one.

A **cover** task should instead print `reached cover statement ...` with a `.vcd` trace for each
cover. That proves the scenario is possible, so the assertions are not passing because their
condition never happens.

On a failure, the log prints `Assert failed in ...` with the property's file and line. It also
writes a counterexample trace (`trace.vcd`) that you can open in GTKWave.

> **Pitfall** An induction failure is not always a bug. The induction step may start from an
> unreachable state. Look at the first cycle of the trace: if that state cannot occur from reset,
> add an assertion that rules it out (a strengthening invariant) instead of changing the design.

## Mutation testing

`test/mutation/mutate.py` prints one line per mutant as it finishes:

```
[ 10] killed (lockstep)  src/pex_engine.v:718: `... delay == 4'd1 ...` -> `... delay != 4'd1 ...`  (87 s)
[ 11] survived           src/pex_engine.v:723: `step_done <= 1'b0;` -> `step_done <= 1'b1;`  (208 s)
```

The fields are: mutant number, verdict (with the suite that caught it), and the change. The final
`results_N.md` adds the score.

- A **killed** mutant shows the tests check that line.
- A **survived** mutant is either a test gap or an **equivalent** mutant, one that cannot change
  any output. Decide which by trying to write a test that tells the two apart (chapter 12).

Mutant 10 above survived the first run. The directed lockstep "step" scenario now kills it.
Mutant 11 is equivalent: the next debug write always clears `step_done`, so setting it early
changes nothing.

## Coverage

`test/coverage/summarize.py <coverage.dat>` prints hit and total counts for lines, branches and
toggles in each source file, as tabulated in chapter 12. Read the lowest file first, then look at
its uncovered lines with `verilator_coverage --annotate`: lines marked with `%000000` were never
run.

## The assembler's timing report

`python -m pexasm prog.pex --timing --fclk 40e6` prints one row per instruction word:

```
addr  line  ticks  source
   2    19      1 B pull                       ; PID
  14    31      4   set   pins, 0        [3]   ; G19 settles (2-cycle synchronizer) before the IRQ
fclk 4e+07 Hz, clkdiv 1: tick = 25.000 ns
```

- **ticks** is the instruction's cost: 1, plus its delay field.
- **B** marks an instruction that can **block** (a FIFO, wait or IRQ). Its time is a minimum,
  not a fixed value.
- The last line converts ticks to time. Protocol timing is budgeted from this report. The USB
  turnaround (chapter 15) is a sum of exactly such rows.

## Summary

| Report | The line that decides |
|---|---|
| `flow.log` | No `[ERROR]` beyond the two known PSM lines, and every checker "clear" |
| `final/metrics.csv` | Violation counts 0, worst slacks positive |
| `stat.rpt`, `chk.rpt`, `latch.rpt` | Area; `0 problems`; no `Latch inferred` |
| `summary.rpt` | Setup and hold WS positive at every corner |
| `max.rpt`, `min.rpt` | `slack (MET)`; know where the path starts (here, the SRAM) |
| `checks.rpt` | Slew and cap violations only on non-critical data pins |
| Global route log | Overflow 0; watch layers near 80 % |
| Detailed route log | Last `Number of violations = 0` |
| `antenna_summary.rpt` | Empty table |
| `irdrop.rpt` | A small percentage drop |
| `lvs.netgen.rpt` | `Circuits match uniquely.` |
| Precheck `results.md` | All ticks |
| cocotb table and `results.xml` | `FAIL=0`; SKIP matches the build |
| SBY `logfile.txt` | `DONE (PASS, rc=0)`; covers reached |
| Mutation results | Every survivor explained: gap or equivalent |

Next: [Glossary](19_glossary.md).
