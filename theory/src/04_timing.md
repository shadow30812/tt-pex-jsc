# Timing
<!-- summary: Why a chip has a maximum clock frequency: paths between flip-flops, setup and hold, slack, clock skew and uncertainty, static timing analysis, process corners, and a line-by-line reading of PEX's worst real path. -->

Simulation tells you whether the logic computes the right values. It assumes every signal
settles instantly. Real gates take time (chapter 1), so a separate question must be answered:
**does every signal settle in time, on every clock edge, on every chip, at every temperature?**
That is timing, and on an ASIC it is checked by analysis, not by simulation.

## Paths between flip-flops

In a synchronous design (one clock, chapter 3) all logic sits between flip-flops. Each
**timing path** starts at a **launch** flip-flop, goes through combinational logic and ends at
a **capture** flip-flop:

<figure>
<svg viewBox="0 0 560 150" width="560" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.6">
<rect x="30" y="40" width="60" height="70"/><text x="44" y="80" fill="currentColor" stroke="none" font-size="13">FF1</text>
<path d="M30 95 l10 7 l-10 7"/>
<line x1="90" y1="60" x2="160" y2="60"/>
<rect x="160" y="35" width="180" height="55" stroke-dasharray="5 3"/>
<text x="185" y="67" fill="currentColor" stroke="none" font-size="12">combinational logic</text>
<line x1="340" y1="60" x2="420" y2="60"/>
<rect x="420" y="40" width="60" height="70"/><text x="434" y="80" fill="currentColor" stroke="none" font-size="13">FF2</text>
<path d="M420 95 l10 7 l-10 7"/>
<line x1="10" y1="135" x2="520" y2="135"/><text x="12" y="128" fill="currentColor" stroke="none" font-size="11">clk</text>
<line x1="20" y1="135" x2="20" y2="102"/><line x1="20" y1="102" x2="30" y2="102"/>
<line x1="410" y1="135" x2="410" y2="102"/><line x1="410" y1="102" x2="420" y2="102"/>
<text x="95" y="52" fill="currentColor" stroke="none" font-size="11">Q</text><text x="400" y="52" fill="currentColor" stroke="none" font-size="11">D</text>
<text x="20" y="25" fill="currentColor" stroke="none" font-size="11">launch</text><text x="425" y="25" fill="currentColor" stroke="none" font-size="11">capture</text>
</svg>
<figcaption>A timing path. On one clock edge FF1 launches a new value; it must reach FF2's D input in time for the next edge, but not so fast that it disturbs the value FF2 is capturing on the same edge.</figcaption>
</figure>

There are also paths from **input ports** to flops and from flops to **output ports**; the
tools treat the outside world as an imaginary flip-flop with a given delay.

## Setup: the path must not be too slow

The value launched at edge *n* must arrive at FF2 at least the **setup time** before edge
*n + 1*:

```
t_clk-to-Q + t_logic + t_setup  <=  T_clk
```

If it arrives later, FF2 captures the old value (or worse, goes metastable, chapter 5). The
slowest path in the design sets the **maximum frequency**, **fmax** = 1 / (smallest
period that meets setup).

## Hold: the path must not be too fast

On edge *n*, FF2 captures the value that FF1 launched on edge *n − 1*. On that same edge
FF1 launches a new value. If the new value races through very short logic and reaches FF2
within the **hold time** after the edge, it corrupts the capture:

```
t_clk-to-Q + t_logic  >=  t_hold
```

The clock period does not appear in the hold equation. **A hold violation cannot be fixed
by slowing the clock**; the chip is simply broken at any frequency. The fix is to add delay
to the short path, typically by inserting buffers. That is why layout tools insert "hold
buffers" (chapter 6).

## Slack

Tools report timing as **slack**:

- **setup slack** = data required time − data arrival time. Positive means the data arrives
  early enough; the slack is how much later it could have been.
- **hold slack** = data arrival time − data required time. Positive means the data stays
  stable long enough.

Negative slack is a **violation**. **WNS** (worst negative slack) is the single worst path;
**TNS** (total negative slack) sums all violations, a measure of how much work is left.

## Clock skew and uncertainty

The clock does not reach every flop at the same moment. It travels through a **clock tree**
of buffers (chapter 6), and different branches have different delays. The difference in
clock arrival between two flops is **skew**.

- If the capture flop's clock arrives *later* than the launch flop's, setup gets easier (the
  data has more time) and hold gets harder.
- If it arrives *earlier*, the opposite.

On top of skew, designers add a safety margin called **clock uncertainty** for clock jitter
(edge-to-edge variation in the period) and modelling error. The tools subtract it from every
path.

> **In PEX** The clock tree of the hardened chip has 221 clock buffers and a worst skew of
> 0.446 ns. The TT flow sets 0.25 ns of clock uncertainty.

## Static timing analysis

You could find the slowest path by simulating every input pattern, but there are far too many.
**Static timing analysis** (STA) instead examines the circuit's *structure*: for every path,
add up the delays of its cells and wires, without caring about logic values. It is fast,
exhaustive and pessimistic (it may report a path that can never actually be exercised, a
**false path**).

STA needs:

| Input | What it gives |
|---|---|
| The netlist | Which cells connect to which |
| **Liberty** files (`.lib`) | Each cell's delay as a table indexed by input slew and output load, plus setup/hold times (chapter 7) |
| **Parasitics** (SPEF) | Each wire's resistance and capacitance, extracted from the layout (chapter 6) |
| **Constraints** (SDC) | The clock period, input and output delays, uncertainty |

The tool PEX's flow uses is **OpenSTA**, inside OpenROAD.

## Process corners

Chapter 1 said transistors get slower at low voltage and high temperature, and that
manufacturing varies. A chip must work across all of it, so STA runs at several **corners**,
each a combination of process, voltage and temperature (PVT):

| Corner | Process | Voltage | Temperature | Worst for |
|---|---|---|---|---|
| slow (`slow_1p08V_125C`) | slow transistors | 1.08 V (−10 %) | 125 °C | setup |
| typical (`typ_1p20V_25C`) | typical | 1.20 V | 25 °C | — |
| fast (`fast_1p32V_m40C`) | fast transistors | 1.32 V (+10 %) | −40 °C | hold |

Setup is checked hardest at the slow corner (everything is slow) and hold at the fast corner
(short paths are shortest).

> **In PEX** From the final layout's STA (LibreLane step 56):
>
> | Corner | Setup slack | Hold slack |
> |---|---|---|
> | slow 1.08 V 125 °C | **+1.429 ns** | +0.609 ns |
> | typical 1.20 V 25 °C | +11.01 ns | +0.288 ns |
> | fast 1.32 V −40 °C | +16.72 ns | **+0.109 ns** |
>
> At the typical corner the chip has 11 ns to spare; all of the difficulty is at the slow
> corner, which is the one that counts.

## Reading a real path

Here is PEX's worst setup path, from `56-openroad-stapostpnr/nom_slow_1p08V_125C/max.rpt`
in the green layout's logs, condensed:

| Time (ns) | Event |
|---|---|
| 0.000 | Clock edge at the `clk` pin |
| 1.230 | Clock reaches engine 1's SRAM, after 5 delay buffers and 2 clock-tree buffers |
| 6.527 | The SRAM's output bit `A_DOUT[1]` changes: **5.30 ns** clock-to-out |
| 6.53 – 13.79 | The bit, which is instruction register bit `ir[1]`, fans out through a chain of buffers (`buf_4`, then `buf_1` driving 8 loads, repeated) to reach every place that decodes it |
| 14.66 | A `mux4_1` selects on it |
| … | More decode and data logic |
| **26.336** | Data arrives at flip-flop `_47110_` (**arrival time**) |
| 27.000 | Next clock edge at the pin |
| 28.255 | It reaches `_47110_`'s clock pin (1.25 ns clock latency) |
| 28.005 | − 0.25 ns clock uncertainty |
| **27.765** | − 0.24 ns library setup time = **required time** |
| | Slack = 27.765 − 26.336 = **+1.429 ns** (MET) |

Three lessons in one path:

1. **The SRAM is slow.** A flip-flop's clock-to-Q is about 0.5 ns; the SRAM macro's is 5.3 ns.
   One fifth of the period is gone before any logic runs.
2. **Fanout costs.** An instruction bit drives a large part of the decoder. The tools split the
   load with a tree of buffers, and each `buf_1` with 8 loads and a long wire takes 0.5 to
   1.1 ns. Fanout and wire length, not logic depth, dominate this path.
3. **Clock latency helps setup here.** The capture flop's clock arrives 1.25 ns after the
   edge, and the launch SRAM's at 1.23 ns, so the skew between them is nearly zero; both
   just add.

> **In PEX** This path is why the clock is 27 ns (37 MHz). With the flip-flop program memory
> PEX met 25 ns (40 MHz); with the SRAM, a 20 ns (50 MHz) attempt failed setup by 1.40 ns
> (`guide/06_hardening.md`). Since every protocol rate comes from the divider (chapter 3),
> a slower clock changes no firmware.

## What the tools do about violations

During layout (chapter 6) the tools fix timing automatically, in this order of preference:

- **resize**: swap a cell for a stronger version of the same function (`nand2_1` →
  `nand2_2`);
- **buffer**: split a high fanout or long wire with buffers (the chain above);
- **move cells closer** together (timing-driven placement);
- **hold fixing**: insert delay buffers on paths that are too fast.

PEX's final netlist contains about 3700 buffers added for timing repair. When the tools
cannot fix a path, you change the design (fewer logic levels, a pipeline register) or the
clock period.

> **In PEX** `src/config.json` sets `PL_RESIZER_HOLD_SLACK_MARGIN` 0.1 ns and
> `GRT_RESIZER_HOLD_SLACK_MARGIN` 0.05 ns: the tool fixes hold until every path has at least
> that much slack, as a safety margin on top of the analysis. The result, +0.109 ns at the
> fast corner, is just above the 0.1 ns target.

## Slew and capacitance limits

Besides setup and hold, STA checks **design rules on electrical quality**:

- **max slew**: a signal's transition time must not exceed a limit (slow edges waste power and
  make delays inaccurate, chapter 1);
- **max capacitance**: a cell must not drive more load than its tables cover.

> **In PEX** The final report lists 131 max-slew and 46 max-capacitance warnings at the slow
> corner. They are counts of nets slightly beyond the library's table limits, mostly long
> high-fanout nets; the flow reports them but does not fail on them, and the timing numbers
> above already include the slow edges.

## Inputs and outputs

Signals that enter or leave the chip have only part of the clock period: the rest is spent
outside. TT's flow constrains every port with an input and output delay relative to `clk`.
For a slow external interface like PEX's host SPI, there is a simpler answer: do not time it
at all, but **synchronise** it (chapter 5) and require the external clock to be much slower
than `clk`.

## Summary

- Every path between flops must meet **setup** (not too slow; fixed by a slower clock or less
  logic) and **hold** (not too fast; fixed only by adding delay).
- **Slack** is the margin; negative slack is a violation.
- **STA** checks every path from cell tables and wire parasitics, at several PVT **corners**:
  setup at slow, hold at fast.
- PEX's worst path starts at the SRAM's 5.3 ns output and spends most of its time in fanout
  buffers; it meets 27 ns with 1.43 ns to spare.

Next: [Asynchronous inputs and metastability](05_async.md).
