# From transistors to chips
<!-- summary: What a chip physically is: transistors as switches, CMOS gates, layers of metal, the manufacturing process, the PDK and the standard cells that every digital design is built from. -->

You know a NAND gate as a symbol with a truth table. This chapter explains what that gate
*is* on a piece of silicon, because every later idea (timing, area, routing congestion, DRC,
power) comes from these physical facts.

## What an integrated circuit is

An **integrated circuit** (IC, "chip") is a small slab of silicon, the **die**, on whose
surface millions of transistors and the wires between them are built together in one
manufacturing process. Dies are made many at a time on a round **wafer** (20 or 30 cm across),
then cut apart, put in a **package** (the black plastic body with pins or pads) and tested.

There are two broad ways to get logic onto silicon:

| | FPGA | ASIC |
|---|---|---|
| What it is | A chip full of generic lookup tables and switchable wires; you load a bitstream to configure it | A chip whose transistors and wires are made for your design |
| Change the design | Load a new bitstream, seconds | Make a new chip, months and real money |
| Speed, power, area | Slower and larger for the same logic (the configurability costs) | Fastest, smallest, lowest power |
| Cost of the first one | Buy a board | Mask set and fabrication (shared shuttles make this cheap, chapter 2) |

**ASIC** means *application-specific integrated circuit*: a chip made for one design. PEX is
an ASIC. Its trick is that the ASIC itself is *programmable* (chapter 9), so it keeps some of
an FPGA's flexibility without being an FPGA.

## The transistor as a switch

Digital chips use **MOSFETs** (metal-oxide-semiconductor field-effect transistors). For digital
design you only need the switch model. A MOSFET has three terminals that matter: **gate**,
**source** and **drain**. The voltage on the gate decides whether a channel conducts between
source and drain.

| Type | Conducts when the gate is | Good at passing | Symbol idea |
|---|---|---|---|
| **nMOS** | high (1) | a strong 0 (pulls down to ground) | switch to ground |
| **pMOS** | low (0) | a strong 1 (pulls up to the supply) | switch to the supply |

The gate is separated from the channel by a very thin insulating oxide, so (ideally) no current
flows *into* the gate. The gate behaves like a small **capacitor**: to switch a transistor you
must charge or discharge that capacitance. This single fact is the origin of almost all delay
and dynamic power in a digital chip.

The supply voltage is called **VDD** (1.2 V for the core logic of the process PEX uses) and
ground is **VSS** (0 V).

## CMOS logic

**CMOS** (complementary MOS) builds every gate from two networks:

- a **pull-up network** of pMOS transistors between VDD and the output;
- a **pull-down network** of nMOS transistors between the output and VSS.

They are built as logical complements, so for every input combination exactly one network
conducts. The output is always actively driven to 1 or 0, and (apart from leakage) no current
flows from VDD to VSS once the output has settled. That is why CMOS uses so little power when
nothing switches.

<figure>
<svg viewBox="0 0 520 275" width="520" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="2">
<text x="20" y="20" fill="currentColor" stroke="none" font-size="14" font-weight="bold">Inverter</text>
<line x1="120" y1="30" x2="120" y2="60"/><text x="128" y="40" fill="currentColor" stroke="none" font-size="13">VDD</text>
<rect x="100" y="60" width="40" height="40"/><text x="146" y="85" fill="currentColor" stroke="none" font-size="13">pMOS</text>
<line x1="120" y1="100" x2="120" y2="150"/><line x1="120" y1="125" x2="200" y2="125"/>
<text x="206" y="130" fill="currentColor" stroke="none" font-size="13">OUT = NOT A</text>
<rect x="100" y="150" width="40" height="40"/><text x="146" y="175" fill="currentColor" stroke="none" font-size="13">nMOS</text>
<line x1="120" y1="190" x2="120" y2="220"/><text x="128" y="235" fill="currentColor" stroke="none" font-size="13">VSS</text>
<line x1="40" y1="125" x2="80" y2="125"/><line x1="80" y1="80" x2="80" y2="170"/><line x1="80" y1="80" x2="100" y2="80"/><line x1="80" y1="170" x2="100" y2="170"/>
<text x="18" y="130" fill="currentColor" stroke="none" font-size="13">A</text>
<text x="300" y="20" fill="currentColor" stroke="none" font-size="14" font-weight="bold">2-input NAND</text>
<line x1="330" y1="40" x2="470" y2="40"/><text x="480" y="44" fill="currentColor" stroke="none" font-size="13">VDD</text>
<rect x="320" y="60" width="30" height="34"/><rect x="440" y="60" width="30" height="34"/>
<line x1="335" y1="40" x2="335" y2="60"/><line x1="455" y1="40" x2="455" y2="60"/>
<line x1="335" y1="94" x2="335" y2="115"/><line x1="455" y1="94" x2="455" y2="115"/><line x1="335" y1="115" x2="455" y2="115"/>
<line x1="395" y1="115" x2="395" y2="130"/><line x1="395" y1="122" x2="500" y2="122"/><text x="462" y="140" fill="currentColor" stroke="none" font-size="13">OUT</text>
<rect x="380" y="130" width="30" height="34"/><rect x="380" y="176" width="30" height="34"/>
<line x1="395" y1="164" x2="395" y2="176"/><line x1="395" y1="210" x2="395" y2="228"/><text x="403" y="240" fill="currentColor" stroke="none" font-size="13">VSS</text>
<text x="300" y="82" fill="currentColor" stroke="none" font-size="12">A</text><text x="476" y="82" fill="currentColor" stroke="none" font-size="12">B</text>
<text x="362" y="152" fill="currentColor" stroke="none" font-size="12">A</text><text x="362" y="198" fill="currentColor" stroke="none" font-size="12">B</text>
<text x="270" y="268" fill="currentColor" stroke="none" font-size="11">pMOS in parallel (top), nMOS in series (bottom)</text>
</svg>
<figcaption>CMOS gates. In the NAND, the output is pulled low only when both series nMOS conduct (A = B = 1); otherwise at least one parallel pMOS pulls it high.</figcaption>
</figure>

Two consequences you will meet again:

- **CMOS gates are naturally inverting.** NAND, NOR and inverters are the cheapest gates.
  An AND is a NAND plus an inverter, so it is bigger and slower. Synthesis tools know this and
  build logic mostly from inverting gates and compound "AND-OR-invert" cells (below).
- **Series transistors are slow.** A 4-input NAND has four nMOS in series; their resistances
  add. So wide gates are slower than a tree of narrow ones.

## Why gates have delay

Every gate output drives a **load capacitance**: the gates of the transistors it feeds, plus
the capacitance of the wire itself. The driving transistor acts like a resistor charging that
capacitor, so the output rises or falls like an RC circuit. Delay grows with:

- **load**: more gates driven (**fanout**) and longer wires mean more capacitance;
- **drive strength**: a bigger (wider) transistor has lower resistance and charges faster,
  but it is larger and itself presents more input capacitance to *its* driver;
- **input slope**: a gate whose input changes slowly (a slow **slew**, or transition time)
  switches slowly too, so slow edges propagate;
- **supply voltage and temperature**: lower VDD and higher temperature make transistors weaker
  and slower; manufacturing variation makes some chips faster than others (chapter 4,
  "corners").

That is why the same logic function exists in several sizes in a cell library (`buf_1`,
`buf_2`, `buf_4`, `buf_8`), and why tools insert **buffers** on long or heavily loaded wires.

> **Note** At 130 nm, wires are still short enough that gate delay dominates most paths, but a
> wire that crosses a 1.7 mm die is not negligible: it is a long resistor with a lot of
> capacitance, and the tools model it (chapter 6, "parasitic extraction").

## Where the power goes

| Kind | Cause | Formula idea |
|---|---|---|
| **Dynamic (switching)** | Charging and discharging load capacitance each time a node toggles | P ≈ α · C · VDD² · f (α = fraction of cycles a node toggles, f = clock frequency) |
| **Internal** | Short-circuit current during a transition (both networks briefly on) and the cell's own internal nodes | Grows with switching activity |
| **Leakage (static)** | Transistors that are "off" still conduct a tiny current | Grows with temperature and with smaller processes |

The clock is the busiest signal in any chip: it toggles every cycle and drives every
flip-flop, so the clock network is a large share of dynamic power.

> **In PEX** The hardened chip uses about **5.2 mW** at 37 MHz in the typical corner: 4.19 mW
> internal, 0.93 mW switching and only 0.05 mW leakage (`final/metrics.json` of the green
> layout run, keys `power__*`). Leakage is tiny at 130 nm; in a modern 5 nm chip it would be a
> large fraction.

## How a chip is built: layers and masks

A chip is made by repeating a cycle many times: coat the wafer with a light-sensitive resist,
expose it through a **mask** (a stencil for one layer), develop, then etch, deposit or implant
material where the mask allowed. Each repetition builds one **layer**. In order from the
bottom:

1. **Substrate and wells**: the silicon itself, doped to make regions for nMOS and pMOS.
2. **Active (diffusion)**: where transistor sources and drains are.
3. **Poly**: polysilicon lines; where poly crosses active, it forms a transistor gate.
4. **Contacts**: vertical connections from poly/active up to the first metal.
5. **Metal layers** (Metal1, Metal2, ...): horizontal sheets of wiring, separated by
   insulator, connected to each other by **vias** (vertical plugs).
6. **Passivation and pads**: a protective top coat with openings for the bond pads.

The transistors all live at the bottom. Everything above them is wiring. Lower metal layers
are thin and closely spaced (for local connections inside and between cells); upper layers are
thicker (lower resistance, for long wires and power).

Each metal layer has a **preferred direction**: on one layer wires run horizontally, on the
next vertically, and so on. Alternating directions lets wires cross each other by changing
layer through a via, the way a street grid uses bridges.

> **In PEX** Tiny Tapeout projects route signals on Metal2 to Metal4 only (Metal1 is mostly
> used inside cells and for the power rails; the fifth and thickest layer, TopMetal1, carries
> the power grid). That
> leaves **Metal3 as the only horizontal signal layer**. This one fact caused most of PEX's
> layout failures: horizontal wires piled up in Metal3 until the router ran out of room
> (chapter 6, and [guide 08](../../guide/08_sram.md)).

### Why there are design rules

Lithography and etching are not perfect. Two metal lines drawn too close may merge (a
**short**); a line drawn too thin may break (an **open**); a via too close to an edge may miss.
The manufacturer measures what its process can reliably make and publishes it as **design
rules**: minimum width, minimum spacing, minimum enclosure, minimum area, required density of
metal, and many more. A layout that breaks a rule might still work, or might fail on some dies;
the manufacturer will not accept it. Checking these rules is **DRC** (design rule check,
chapter 7).

## The process and the PDK

A **process** (or "technology", "node") is one manufacturer's recipe: the layers, materials,
dimensions and electrical behaviour. Processes are named by a characteristic length, which
historically was the minimum transistor gate length: "130 nm" means transistor gates about
130 nanometres long. Smaller nodes give faster, smaller, lower-power transistors but cost far
more to use.

To design for a process you need its **PDK** (process design kit), the bundle of files the
tools read:

| Part of a PDK | What it contains | Used by |
|---|---|---|
| Design rules (DRC deck) | Every geometric rule, as a script for a checker | KLayout, Magic (DRC) |
| Device models (SPICE) | Equations for how the transistors behave electrically | Analog simulation, characterising cells |
| Layer definitions, technology LEF | Layer names, routing pitches and directions, via shapes | Placement and routing |
| **Standard cell library** | Ready-made, verified layouts of logic gates and flip-flops | Synthesis, placement, timing |
| I/O cells | Pad drivers that connect the die to the outside world | The chip's ring of pads |
| Memory macros (optional) | Ready-made SRAM blocks | Designs that need dense memory |
| LVS rules, extraction rules | How to extract a netlist and parasitics from a layout | LVS, timing signoff |

An **open-source PDK** publishes all of this freely. IHP's PDK is one of the few, together
with SkyWater's SKY130 and GlobalFoundries' GF180MCU; that is what makes free tools and Tiny
Tapeout possible.

> **In PEX** The process is **IHP SG13CMOS5L**, a 130 nm CMOS process from IHP (Leibniz
> Institute for High Performance Microelectronics, Germany), core supply 1.2 V. It is the
> CMOS-only, 5-metal-layer variant of IHP's SG13G2 process (which adds fast SiGe bipolar
> transistors). The two share the standard cell design and the SRAM macros, which is why PEX
> can use an SRAM designed for SG13G2 (chapter 8).

## Standard cells

Designing every transistor by hand is impossible for a design of tens of thousands of gates.
Instead, the PDK provides a **standard cell library**: a few hundred pre-designed gates, each
a small layout that has been drawn, checked and **characterised** (its delay and power
measured by simulation for many input slopes and output loads).

All standard cells have the **same height** and power rails in the same place: VDD along the
top edge, VSS along the bottom. Their width varies with complexity. So cells can be placed
side by side in **rows**, like books on shelves, and their power rails join automatically into
continuous lines. Alternate rows are flipped upside down so neighbouring rows share a rail.

<figure>
<svg viewBox="0 0 560 170" width="560" xmlns="http://www.w3.org/2000/svg" stroke="currentColor" fill="none" stroke-width="1.5">
<rect x="10" y="20" width="540" height="8" fill="currentColor" opacity=".35"/><text x="12" y="16" fill="currentColor" stroke="none" font-size="12">VDD rail (Metal1)</text>
<rect x="10" y="78" width="540" height="8" fill="currentColor" opacity=".35"/><text x="556" y="86" fill="currentColor" stroke="none" font-size="12" text-anchor="end"></text>
<rect x="10" y="136" width="540" height="8" fill="currentColor" opacity=".35"/><text x="12" y="160" fill="currentColor" stroke="none" font-size="12">VDD rail (shared by row 2, flipped)</text>
<text x="420" y="74" fill="currentColor" stroke="none" font-size="12">VSS rail, shared by rows 1 and 2</text>
<rect x="14" y="28" width="40" height="50"/><text x="20" y="57" fill="currentColor" stroke="none" font-size="11">inv</text>
<rect x="54" y="28" width="60" height="50"/><text x="60" y="57" fill="currentColor" stroke="none" font-size="11">nand2</text>
<rect x="114" y="28" width="150" height="50"/><text x="120" y="57" fill="currentColor" stroke="none" font-size="11">dfrbpq (flip-flop)</text>
<rect x="264" y="28" width="30" height="50" stroke-dasharray="3 3"/><text x="266" y="57" fill="currentColor" stroke="none" font-size="10">fill</text>
<rect x="294" y="28" width="90" height="50"/><text x="300" y="57" fill="currentColor" stroke="none" font-size="11">a21oi</text>
<rect x="14" y="86" width="90" height="50"/><text x="20" y="115" fill="currentColor" stroke="none" font-size="11">mux2</text>
<rect x="104" y="86" width="50" height="50"/><text x="110" y="115" fill="currentColor" stroke="none" font-size="11">buf_4</text>
<rect x="154" y="86" width="40" height="50" stroke-dasharray="3 3"/><text x="158" y="115" fill="currentColor" stroke="none" font-size="10">fill</text>
<rect x="194" y="86" width="70" height="50"/><text x="200" y="115" fill="currentColor" stroke="none" font-size="11">xor2</text>
</svg>
<figcaption>Standard cells in rows: equal height, variable width, power rails shared along the row edges. Gaps are filled with "fill" cells.</figcaption>
</figure>

Kinds of cells you will see in a netlist:

| Cell kind | Examples (IHP names) | What it is for |
|---|---|---|
| Inverters, buffers | `inv_1`, `buf_1` ... `buf_8` | Invert; re-drive a signal with more strength |
| Simple gates | `nand2_1`, `nor3_1`, `and2_1`, `xor2_1` | Basic logic; the number is the input count |
| Compound gates | `a21oi_1` = NOT((A1 AND A2) OR B1), `o21ai_1` = NOT((A1 OR A2) AND B1), `a22oi`, `a221oi` | Several levels of logic in one cell, cheaper and faster than separate gates |
| Multiplexers | `mux2_1`, `mux4_1` | Select one of 2 or 4 inputs |
| Flip-flops | `dfrbpq_1` (D flip-flop with reset) | State; the only cells that hold a value across clock edges |
| Tie cells | `tiehi`, `tielo` | A constant 1 or 0 (inputs are never wired straight to a power rail, to protect the thin gate oxide) |
| Clock buffers | `buf` cells used in the clock tree | Distribute the clock with equal delay |
| Fill, decap, tap | fill cells | Fill gaps in rows so the layers stay continuous; decoupling capacitance; well ties |
| Antenna diodes | antenna cells | Protect gates during manufacturing (chapter 7) |

The suffix `_1`, `_2`, `_4` is the **drive strength**: bigger number, stronger (wider)
transistors, more area, more input capacitance.

> **In PEX** The synthesised netlist of the submitted layout contains (most common first)
> 3053 `buf_1`, 2529 `nor2_1`, 2418 `nand2_1`, 2105 `a21oi_1`, 1970 `o21ai_1`, 1803
> `tiehi`, **1800 `dfrbpq_1` flip-flops**, 1196 `a22oi_1` and 1004 `mux2_1`
> (`GDS_logs/runs/wokwi/06-yosys-synthesis/*.nl.v` in the run artifacts). Notice how the
> inverting gates (NOR, NAND, AOI, OAI) dominate, as CMOS predicts. The 1803 `tiehi` cells
> are almost one per flip-flop: PEX uses synchronous reset (chapter 5), so the flip-flop
> cell's asynchronous reset pin is unused and must be held inactive by a tie cell.

### Cells per tile, area and utilisation

The area a design needs is roughly the sum of its cell areas. But you cannot fill a die to
100 %: wires need room above and between cells, the clock tree and timing repair add cells,
and the router needs space to make the connections. The fraction of the core area covered by
real cells is the **utilisation**. Simple designs route at 50 to 70 %; designs with a lot of
wiring between distant parts route only at much lower utilisation.

> **In PEX** The submitted layout has 30,285 standard cells plus 2 SRAM macros on a die of
> 1,225,260 µm² (8x4 Tiny Tapeout tiles, about 1724 x 711 µm), at **33.5 % utilisation**.
> That sounds empty, but it is what routing needed: denser placements overflowed the single
> horizontal layer (chapter 6).

## Flip-flops, physically

A D flip-flop is built from two **latches** (a latch is transparent while its clock input is
at one level and holds while it is at the other), arranged master-slave so the output changes
only at the clock edge. That internal structure is why a flip-flop has timing requirements
(chapter 4):

- **setup time**: D must be stable for a short time *before* the clock edge, so the master
  latch has captured it when it closes;
- **hold time**: D must stay stable for a short time *after* the edge, so the new value does
  not race into the master before it has closed;
- **clock-to-Q delay**: after the edge, the new value takes time to appear at Q.

A flip-flop is also much larger than a NAND gate (roughly 5 to 8 times the area), which is why
storing a lot of bits in flip-flops is expensive (chapter 8).

## Summary

- A chip is transistors at the bottom and many layers of metal wiring above them, made layer by
  layer through masks.
- CMOS gates are pull-up and pull-down networks; they are naturally inverting and draw power
  mainly when they switch.
- Delay is a transistor charging a capacitance; it depends on load, drive strength, slope,
  voltage and temperature.
- The PDK holds the rules and building blocks of a process; the standard cell library is the
  set of gates a digital design is made of.
- Area, wiring and utilisation matter as much as logic: PEX's hardest problems were about
  where wires could go, not about logic.

Next: [Tiny Tapeout and the competition](02_tinytapeout.md).
