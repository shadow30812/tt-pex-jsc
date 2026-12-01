# From RTL to layout
<!-- summary: The physical design flow step by step, following the 71 steps of PEX's real LibreLane run: synthesis, floorplan, power grid, placement, clock tree, routing, fill, extraction and the checks between them, then PEX's layout history as a worked example. -->

This chapter follows Verilog all the way to **GDS**, the file the factory makes masks from.
The process has many names: *physical design*, *place and route* (P&R), *implementation*,
*hardening* (Tiny Tapeout's word), *RTL-to-GDS*. Its stages are the same everywhere; the
tools differ. PEX uses **LibreLane**, an open-source flow that drives **Yosys** (synthesis),
**OpenROAD** (floorplan to routing and timing), **Magic** and **KLayout** (layout editing,
GDS writing, checks) and **Netgen** (LVS).

## The big picture

<figure>
<svg viewBox="0 0 620 120" width="620" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.5">
<g font-size="11" fill="currentColor" stroke="none" text-anchor="middle">
<text x="45" y="62">RTL</text><text x="125" y="56">synthesis</text><text x="125" y="70">(netlist)</text>
<text x="205" y="56">floorplan</text><text x="205" y="70">+ power</text>
<text x="285" y="62">placement</text><text x="365" y="56">clock</text><text x="365" y="70">tree</text>
<text x="445" y="62">routing</text><text x="525" y="56">signoff</text><text x="525" y="70">checks</text>
<text x="595" y="62">GDS</text>
</g>
<rect x="15" y="40" width="60" height="40" rx="5"/><rect x="90" y="40" width="70" height="40" rx="5"/>
<rect x="170" y="40" width="70" height="40" rx="5"/><rect x="250" y="40" width="70" height="40" rx="5"/>
<rect x="330" y="40" width="70" height="40" rx="5"/><rect x="410" y="40" width="70" height="40" rx="5"/>
<rect x="490" y="40" width="70" height="40" rx="5"/><rect x="570" y="40" width="45" height="40" rx="5"/>
<path d="M75 60h15M160 60h10M240 60h10M320 60h10M400 60h10M480 60h10M560 60h10"/>
<path d="M285 85 v20 h240 v-20" stroke-dasharray="4 3"/>
<text x="330" y="115" fill="currentColor" stroke="none" font-size="10">timing analysis and repair after every physical step</text>
</svg>
<figcaption>The RTL-to-GDS flow. Each stage hands a more physical description to the next.</figcaption>
</figure>

In LibreLane every step writes a numbered directory in `runs/<tag>/`. PEX's green run has 71,
and the tables below walk them in order. You can open the same directories in the downloaded
artifact of any `gds` run (chapter 16).

## Synthesis (steps 1–12)

| Step | What happens |
|---|---|
| 01 `verilator-lint`, 02–04 lint checkers | Lint the RTL (chapter 3); errors stop the flow |
| 06 `yosys-synthesis` | Turn RTL into a netlist of standard cells |
| 07 `yosys-unmappedcells`, 08 `yosyssynthchecks`, 09 `netlistassignstatements` | Check that every piece mapped to a real cell, no latches or loops slipped in |
| 10 `checksdcfiles`, 11 `checkmacroinstances` | Timing constraints exist; every macro named in the config exists in the netlist |
| 12 `staprepnr` | First timing analysis, with estimated wires |

**Synthesis** does three things:

1. **Elaboration**: read the Verilog, apply parameters and `generate`, flatten the hierarchy
   into one big circuit of generic gates, adders, muxes and flops.
2. **Optimisation**: simplify the logic (constant propagation, removing unused logic,
   sharing common subexpressions, re-encoding state machines).
3. **Technology mapping**: express everything as cells from the library (chapter 1), choosing
   between, say, an AND-OR-invert cell and three separate gates. The mapper (ABC, inside
   Yosys) optimises for delay and area.

Anything synthesis finds unused is removed, including logic you thought you needed. A
register whose output is never read disappears, and so does everything that only feeds it.

> **Pitfall** An unconnected output can make a whole block vanish. If your area after
> synthesis is suspiciously small, check the warnings for removed cells and undriven outputs.

> **In PEX** Synthesis gives 30,285 standard cells for the submitted build (2 engines, codec in
> engine 1, SRAM program memories). The most common are `buf_1` 3053, `nor2_1` 2529,
> `nand2_1` 2418, `a21oi_1` 2105, `o21ai_1` 1970 and `dfrbpq_1` (flip-flop) 1800. A
> **macro** like the SRAM is not synthesised; the netlist just instantiates it as a black box
> (chapter 8).

## Floorplan (steps 13–20)

| Step | What happens |
|---|---|
| 13 `floorplan` | Set the die size and the **core** area inside it; create cell **rows** |
| 14 `dumprcvalues` | Record per-layer wire resistance and capacitance for estimates |
| 15 `checkmacroantennaproperties`, 16 `setpowerconnections` | Prepare macros |
| 17 `manualmacroplacement` | Put each macro where the config says |
| 18 `cutrows` | Remove cell rows under macros |
| 19 `tapendcapinsertion` | Insert **tap cells** and **end caps** |
| 20 `addpdnobstructions` | Keep the power grid away from certain areas |

The **floorplan** fixes the geometry: the die outline (for TT, exactly the tile area,
1724 × 711 µm for 8x4), the core inside it, and horizontal **rows** of fixed height that standard
cells snap into (chapter 1's picture). **Macros** are placed first, by hand, because they are
big and everything else flows around them.

**Tap cells** connect the silicon substrate and wells to VSS and VDD at regular intervals; without
them the transistors' bodies could float and the chip could **latch up** (a parasitic short
between the supplies). **End caps** finish each row cleanly at its edges.

> **In PEX** `src/config.json` places the two SRAMs at (3.36, 3.78) µm and (1442.08, 3.78) µm:
> the bottom-left and bottom-right corners, flipped (`FS`) so their pins face up into the
> logic.

## Power distribution (steps 21–24)

Every cell needs VDD and VSS. The **power distribution network** (PDN) is a grid of wide
metal **stripes** on the upper layers connected down through vias to the thin **rails** along
each cell row. It must be wide enough that the voltage drop along it (**IR drop**, chapter 7)
stays small, and it uses routing space that signals then cannot use.

| Step | What happens |
|---|---|
| 21 `generatepdn` | Build the grid (OpenROAD's `pdngen`) |
| 22 `extendpowerstripes` | PEX's own plugin: connect the SRAM macros' power pins to the grid |
| 23 `removepdnobstructions` | Lift the temporary obstructions from step 20 |
| 24 `addroutingobstructions` | Forbid signal routing in given rectangles (over the macros) |

> **In PEX** The default grid generator does not connect the SRAM's power pins (`VDD!`,
> `VDDARRAY!`, `VSS!`), so PEX substitutes a custom step from
> `librelane_plugin_sram_pdn.py` (`Project.ExtendPowerStripes`) that extends the stripes down
> to them. The stripe pitch is matched to the macro's power columns (`PDN_VPITCH` 44.96 µm).
> `ROUTING_OBSTRUCTIONS` keep signal wires off Metal4 over the macros. Chapter 8 explains why.

## Placement (steps 25–35)

**Placement** decides where every one of the 30,000 cells goes. It runs in two phases:

- **Global placement** treats cells as soft objects and spreads them to minimise total wire
  length, like particles that attract along their connections and repel by density. Cells may
  still overlap.
- **Detailed placement** (**legalisation**) snaps each cell into a legal row position with no
  overlaps, moving it as little as possible.

| Step | What happens |
|---|---|
| 25 `globalplacementskipio` | A first rough placement, ignoring pins |
| 26 `ioplacement`, 27 `customioplacement`, 28 `applydeftemplate` | Place the top-level pins; for TT, a template fixes them to match the mux |
| 29 `globalplacement` | The real global placement |
| 31 `powergridviolations` | Check every cell can reach power |
| 32 `stamidpnr` | Timing with placed cells and estimated wires |
| 33 `repairdesignpostgpl` | Fix slew, capacitance and fanout: buffers, resizing (chapter 4) |
| 35 `detailedplacement` | Legalise |

The key knob is the **target density**: how tightly global placement packs cells locally. A
high target leaves big empty areas and dense clusters; a low one spreads cells over the whole
die. Dense clusters mean many wires in a small area: **congestion**.

> **In PEX** `PL_TARGET_DENSITY_PCT` is 35 for the submitted build (the TT default is 60).
> At 60, placement used only part of the die and Metal3 overflowed (see the history below).

## Clock tree synthesis (steps 36–39)

Up to here the clock is an ideal net with zero delay. In reality one `clk` pin cannot drive
1800 flip-flop clock pins and two SRAMs across a 1.7 mm die. **Clock tree synthesis** (CTS)
builds a tree of buffers that delivers the clock to every **sink** with the smallest possible
**skew** (chapter 4) and acceptable slew.

| Step | What happens |
|---|---|
| 36 `cts` | Build the clock tree (OpenROAD's TritonCTS) |
| 37 `stamidpnr-1` | Timing with the real clock tree: from now on skew is real |
| 38 `resizertimingpostcts` | Fix setup and hold with the real clock, including **hold buffers** |

> **In PEX** The tree has 221 clock buffers and 0.446 ns worst skew; the worst path in
> chapter 4 shows the clock passing five `delaybuf` cells and two tree levels before it reaches
> a flop.

## Routing (steps 40–52)

**Routing** draws the actual wires. Like placement it has two phases:

- **Global routing** divides the die into a grid of tiles (**GCells**) and decides which
  tiles and layers each net passes through, counting how many tracks each tile has. When a
  tile has more nets than tracks the excess is **overflow**: a forecast of trouble.
- **Detailed routing** draws exact wires and vias on the routing tracks, obeying every
  design rule (spacing, width, via enclosure). It runs repeated iterations, ripping up and
  rerouting wires that violate rules until none remain, or it gives up.

| Step | What happens |
|---|---|
| 40 `globalrouting` | Global routing, with a congestion report per layer |
| 41 `checkantennas`, 42 `diodesonports`, 43 `repairantennas` | Find and fix **antenna** violations (chapter 7) by adding diode cells |
| 44 `stamidpnr-3` | Timing with globally routed wires |
| 45 `detailedrouting` | Detailed routing (TritonRoute) |
| 46 `removeroutingobstructions` | Lift step 24's obstructions |
| 47–50 | Antennas again; the router's own DRC count must be zero; no pin left unconnected |
| 51 `reportwirelength`, 52 | Report and check wire lengths |

Routing layers alternate direction: one layer horizontal, the next vertical, so wires can
cross without touching. Each layer has a **preferred direction**.

> **In PEX** SG13CMOS5L has five metal layers: Metal1 to Metal4 and a thick TopMetal1. TT
> allows signal routing only on Metal2 to Metal4 (Metal1 is inside the cells; the power grid
> uses vertical Metal4 stripes and horizontal TopMetal1). With Metal2 and Metal4 vertical,
> **Metal3 is the only horizontal routing layer** for the whole design, and it ran out first.
> The final layout has 2,545,183 µm (2.5 m) of wire and 228,638 vias, with 0 routing DRC
> errors and 491 antenna diode cells.

## Finishing (steps 53–64)

| Step | What happens |
|---|---|
| 53 `fillinsertion` | Fill every empty row space with **filler** and **decap** cells |
| 54 `cellfrequencytables` | Count cells by type |
| 55 `rcx` | **Parasitic extraction**: compute each wire's R and C from its real geometry (SPEF) |
| 56 `stapostpnr` | **Signoff STA** at every corner with the extracted parasitics (chapter 4's numbers) |
| 57 `irdropreport` | Voltage drop on the power grid |
| 58 `magic-streamout`, 59 `klayout-streamout` | Write the **GDS** |
| 60 `klayout-render` | Render a picture of the layout |
| 61 `magic-writelef` | Write the **LEF** abstract of the whole design |
| 63 `spiceextraction` | Extract a transistor-level netlist from the layout for LVS |
| 64 `illegaloverlap` | Check that nothing overlaps that should not |

**Filler cells** keep the wells and implant layers continuous along each row (manufacturing
needs that); **decap** cells are fillers with capacitors between VDD and VSS that steady the
supply when many cells switch at once.

> **In PEX** Fill insertion added 79,037 instances, more than twice the 30,285 logic cells: the
> design is at 33.5 % utilisation, so two thirds of the rows are fill. The final layout has
> 109,324 instances in total.

## Verification of the layout (steps 65–71)

| Step | What happens |
|---|---|
| 65 `netgen-lvs`, 66 | **LVS**: layout netlist equals synthesised netlist |
| 67 `setupviolations`, 68 `holdviolations` | Fail if any corner violates setup or hold |
| 69 `maxslewviolations`, 70 `maxcapviolations` | Report slew and capacitance violations (non-fatal) |
| 71 `reportmanufacturability` | Summary: DRC, LVS, antenna |

These checks are the subject of chapter 7. The final files land in `runs/<tag>/final/`:
`gds/`, `lef/`, `def/`, `lib/`, `spef/`, `sdf/`, `nl/` (netlists) and `metrics.json`.

## Congestion, density and utilisation

Two numbers are easy to confuse:

- **Utilisation** = total area of the logic cells ÷ core area. A property of the design.
  PEX: 33.5 %.
- **Target density** = how dense global placement may make any local region. A setting.

Low utilisation does not prevent congestion. If placement packs 33 % of the area worth of cells
into half the die, that half is twice as dense, and its wires must squeeze through it. Setting the
density target close to the utilisation forces cells (and their wires) to spread evenly.

## PEX's layout history

![PEX layout](../../docs/figures/layout.png)

*The submitted layout, 1724 × 711 µm. The two orange blocks in the bottom corners are the SRAM
program memories; everything else is standard cells and their wiring.*

PEX needed about ten full runs to reach a green layout. Each run takes hours on GitHub's
free runners, so each failure was studied from the step logs before the next push. The
sequence is a good illustration of everything above:

| Attempt | Change | Outcome | Lesson |
|---|---|---|---|
| Flip-flop program memory, 20 ns | First build | Setup −1.40 ns at the slow corner | Decode is too slow for 50 MHz: clock to 25 ns |
| Flip-flop, 25 ns | | Cancelled at GitHub's 6 h job limit, still routing | 2000 flops of program memory congest the die |
| Flip-flop, 32 words | Half the program memory | **Green**, 38,266 cells, 42.3 % utilisation | The rest of the chip is fine; memory is the problem |
| SRAM macro | Program memory as two macros (chapter 8) | 4 Metal4 shorts, setup −0.64 ns | Macro's 5.3 ns clock-to-out: clock to 27 ns; obstruction over the macro |
| SRAM, density 60 | | 55 shorts, Metal3 overflow 5920 | Cells crowded into part of the die; wires forced across the macros |
| SRAM, density 35 / 40 | Spread the cells | 20 and 8 shorts | Better, but nets still cross a mid-die macro |
| SRAM, density 30 | | **Green** | Near-uniform spread gives Metal3 room everywhere |
| SRAM, macros in the corners | Nothing has to cross a macro | **Green** | Saved as a snapshot |
| Corner + codec in engine 1 | The submitted build, density 35 | **Green**, setup +1.43 ns | Corner placement also freed the middle for timing |

> **In PEX** `guide/06_hardening.md` and `guide/08_sram.md` have every run with its GitHub run
> number and the log lines that diagnosed it. The approach that worked: read the global
> routing congestion report (step 40) and the detailed router's first iteration count, and
> fix the cause (crowding, a blocked crossing) instead of retrying.

> **Try it** Download the `gds` artifact from any green run, open
> `runs/wokwi/40-openroad-globalrouting/*.log`, and find the "Final congestion report"
> table. A layer with large "Total Overflow" predicts detailed-routing errors.

## Summary

- Synthesis maps RTL to cells; the floorplan fixes the die, rows and macros; the PDN brings
  power; placement positions cells; CTS builds the clock tree; routing draws wires; fill,
  extraction and signoff finish the job.
- Timing is analysed and repaired after every physical step, each time with more realistic
  wires.
- Congestion comes from local density, not total utilisation; the density target and macro
  placement control it.
- On Tiny Tapeout, Metal3 is the only horizontal routing layer, and PEX's hardest problems
  were all about horizontal wires.

Next: [Signoff: proving the layout is right](07_signoff.md).
