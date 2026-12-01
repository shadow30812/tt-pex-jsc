# Signoff: proving the layout is right
<!-- summary: The checks a layout must pass before tape-out (DRC, LVS, antenna, timing, IR drop), the file formats the flow reads and writes (GDS, LEF, DEF, Liberty, SPEF, SDF, SPICE), Tiny Tapeout's precheck, and gate-level simulation. -->

**Signoff** is the set of checks that must all pass before a layout is released to the
factory. Each answers a different question:

| Check | Question | Catches |
|---|---|---|
| **DRC** | Can the factory make this geometry? | Wires too thin or too close, missing via enclosure, density |
| **LVS** | Is the geometry the circuit we meant? | Shorts, opens, missing or extra connections |
| **Antenna** | Will manufacturing damage any transistor gate? | Long wires charging gates during etching |
| **STA** | Does it meet timing at every corner? | Setup and hold violations (chapter 4) |
| **IR drop** | Does every cell get enough voltage? | A power grid too thin for the current |
| **Gate-level simulation** | Does the netlist behave like the RTL? | Synthesis surprises, X propagation, reset problems |

None of these replaces functional verification (chapters 10 to 13). They check that the layout
faithfully implements the netlist and can be manufactured; whether the netlist does the right
thing is a separate question.

## DRC: design rule checking

Chapter 1 introduced **design rules**: the foundry's list of geometric constraints, such as
minimum width of a Metal2 wire, minimum spacing between two Metal3 shapes, how far a via must be
enclosed by metal, and minimum and maximum metal density per area. They come from what the
lithography and etching can reliably produce.

A **DRC** tool reads the GDS and checks every shape against every rule, using a **rule deck**
(a script of checks) supplied with the PDK. A modern deck has hundreds of rules. Each
violation is reported with its location and rule name.

DRC is checked at several points:

- the **detailed router** checks its own wires as it goes, and must end with 0 violations
  (LibreLane step 48 `checker-trdrc`);
- a full DRC of the final GDS (KLayout, with IHP's deck) runs in Tiny Tapeout's precheck.

> **In PEX** The router reported 0 DRC violations; the precheck's "KLayout SG13CMOS5L DRC"
> passed. `src/config.json` turns off LibreLane's Magic DRC (`RUN_MAGIC_DRC` 0) because Magic
> flags shapes *inside* the SRAM macro, which IHP has already verified; the precheck runs the
> full KLayout deck on the final GDS instead.

## LVS: layout versus schematic

The layout is just polygons. **LVS** answers: if you read the polygons back as a circuit, is it
the same circuit as the netlist?

1. **Extraction**: a tool (Magic, step 63) recognises devices and connectivity in the layout:
   where metal touches via touches metal, which cell instances sit where. The result is a SPICE
   netlist of the layout.
2. **Comparison**: another tool (Netgen, step 65) compares that netlist with the synthesised
   one as graphs: same cells, same nets, same connections. Names do not have to match; the
   structure must.

LVS catches **shorts** (two nets touching), **opens** (a net broken into pieces), wrong
connections and missing power connections. A layout can pass DRC (every shape legal) and still
fail LVS (legal shapes that connect the wrong things).

> **In PEX** LVS passed with 0 errors. Macros are compared as black boxes: Netgen checks that the
> SRAM's pins connect to the right nets, not what is inside it.

## Antenna effect

During manufacturing, metal layers are etched with plasma, which deposits charge on exposed
metal. A long wire connected only to a transistor gate (nothing else to drain the charge yet,
because the higher layers that will connect it are not built) collects charge like an
**antenna**. If the voltage gets high enough it breaks down the very thin gate oxide, damaging
the transistor.

The rule is a ratio: metal area connected to a gate ÷ gate area, per layer, must stay below a
limit. Fixes:

- add an **antenna diode** cell next to the gate, which gives the charge a safe path to the
  substrate;
- break the long wire with a **jumper** to a higher layer, so the lower segment is short.

> **In PEX** The flow checked antennas after global routing (steps 41–43), inserted diodes
> (`sg13cmos5l_antennanp`), and checked again after detailed routing (step 47). The final
> layout has 491 antenna cells and 0 violations.

## Timing signoff

The STA of chapter 4 is repeated at the end (step 56) with **extracted parasitics**: real wire
resistance and capacitance computed from the final geometry (step 55). This is the number that
counts. Steps 67 and 68 fail the flow if any corner has setup or hold violations.

## IR drop

Current flowing through the resistance of the power grid causes a voltage drop (V = I × R), so
cells far from the supply pins see less than 1.2 V. Less voltage means slower cells (chapter 1),
which STA did not account for. The **IR drop** analysis estimates each cell's current from the
power analysis and computes the voltage across the grid.

> **In PEX** Step 57 reports a worst IR drop of 0.135 mV, tiny compared with 1.2 V: PEX draws
> only about 5 mW, and TT's grid is designed for much more.

## File formats

The flow passes information between tools in a handful of standard files. You will see their
extensions everywhere:

| Format | Contents | Who reads it |
|---|---|---|
| **Verilog netlist** (`.v`, `nl/`) | Cells and connections, no geometry | Simulators, LVS, STA |
| **GDS** / GDSII (`.gds`), OASIS (`.oas`) | The final polygons on every layer: what the masks are made from | The foundry, DRC, viewers |
| **LEF** (`.lef`) | Abstract view of a cell or macro: outline, pin shapes, blocked areas. No transistors | Placement and routing tools |
| **DEF** (`.def`) | A placed and routed design: where each instance is, how each net is routed | Between OpenROAD steps |
| **Liberty** (`.lib`) | Timing and power of each cell, as tables per corner | STA, synthesis |
| **SDC** (`.sdc`) | Timing constraints: clock period, I/O delays, uncertainty | STA, CTS, repair |
| **SPEF** (`.spef`) | Parasitic R and C of every wire | STA after routing |
| **SDF** (`.sdf`) | Delays per cell and wire, for timing simulation | Gate-level simulators |
| **SPICE** (`.spice`, `.cdl`) | Transistor-level netlist | LVS, analog simulation |

The split between **LEF** (outline and pins) and **GDS** (everything) matters for macros: the
router only needs to know where it may not go and where the pins are, so it reads the LEF; the
real SRAM layout is merged in from its GDS when the final file is written.

> **In PEX** The Tiny Tapeout submission folder from the green run holds
> `tt_um_shadow30812_pex.gds`, `.oas`, `.lef`, `.v` (the gate-level netlist) and `.nom.spef`.
> The SRAM macro's LEF, GDS and three Liberty corners are in `macro/RM_IHPSG13_1P_64x16_c2/`.

## Tiny Tapeout's precheck

Because hundreds of projects are combined into one chip, TT adds its own checks in the
`precheck` job:

| Check | Why |
|---|---|
| KLayout SG13CMOS5L DRC | The foundry's full rule deck on your GDS |
| Pin label overlapping drawing, zero area | Shapes that confuse later tools |
| Pin check | Your pins are exactly where TT's template puts them, with the right names |
| Boundary check | The layout fits exactly in your tiles |
| Layer check | Only layers projects are allowed to use |
| Cell name check | Your cell names cannot collide with other projects' |
| Analog pin check | Analog pins (if any) are declared correctly |
| Verilog syntax check | The netlist is readable |

> **In PEX** All ten precheck lines passed on the submitted build; the report is in the
> snapshot at `green_snapshots/green-codec1-corner-2026-12-01/precheck_reports/results.md`.

## Gate-level simulation

**Gate-level simulation** (GLS) runs the same testbench as RTL simulation, but on the
synthesised or final netlist, with each cell simulated by a Verilog model from the PDK. It
catches what equivalence of intent does not:

- **simulation/synthesis mismatches**: RTL that simulates one way and synthesises another
  (incomplete sensitivity lists, `initial` values, `x` comparisons, chapter 3);
- **reset problems**: in GLS every flop starts as **X** (unknown, chapter 11). A flop without
  a reset stays X, and if that X reaches an output the test fails, exactly as an uninitialised
  flop would misbehave in silicon;
- **lost logic**: something synthesis removed that was needed.

GLS can be **zero-delay** (functional, the default in TT: `-DFUNCTIONAL`) or use SDF delays for
timing. TT's flow uses zero-delay GLS, because timing is already proven by STA.

> **In PEX** The `gl_test` job reruns PEX's cocotb chip tests on the final netlist
> (`test/Makefile`, `GATES=yes`; the SRAM uses IHP's behavioural model). The green run's
> gate-level results hold 12 tests (`test_project`, the SPI, UART, I2C and USB tests, the
> protocol-pair tests and `reset_reload`) with 0 failures; the NEC and WS2812 chip tests were
> added after that snapshot and run on the next `gds` build.

## Summary

- **DRC**: geometry is manufacturable. **LVS**: geometry is the intended circuit. **Antenna**:
  manufacturing will not damage gates. **STA**: timing at every corner with real parasitics.
  **IR drop**: the supply holds up.
- Tools exchange GDS (shapes), LEF (abstracts), DEF (placement and routing), Liberty (cell
  timing), SDC (constraints), SPEF (parasitics) and Verilog netlists.
- TT adds a precheck for the shared die; GLS reruns the tests on the real netlist.
- PEX's submitted build is clean on all of them.

Next: [Memories and macros](08_memories.md).
