# 08 SRAM instruction memory

| File | What |
|---|---|
| `src/pex_imem.v` | `IMPL = "FF"` (flip-flops, default) or `IMPL = "SRAM"` (one IHP `RM_IHPSG13_1P_64x16_c2` macro) |
| `src/tt_um_shadow30812_pex.v` | Define `PEX_SRAM` to build both engines with the SRAM; otherwise FF |
| `test/ip/ihp_sram/` | IHP's own Verilog models of the macro (Apache 2.0, unchanged), for simulation only |
| `test/unit/unit_imem.py` | Both implementations against one Python reference |
| CI `pex` workflow | Runs the chip tests and lockstep with the SRAM too, so both builds stay tested |

State: RTL done and verified in simulation (CI runs the chip tests and lockstep with the
SRAM). Hardening on branch `sram-gds`: the first run got through the whole flow in 2 h 45 min
with LVS and antenna clean. The second run met timing and left one trapped net; third run in
progress with that fixed (below).

---

## Theory

### Why bother

Each engine's IMEM is 64 words of 16 bits: 1024 storage bits. As flip-flops that is
1024 flops plus a 64-to-1 read multiplexer 16 bits wide, per engine. In the hardened FF
build, about 2000 of the chip's 3800 flops are IMEM. They dominate area, the clock tree
(fanout 3812) and, above all, routing congestion: detailed routing took 3 to 4.5 hours and
pushed the build past GitHub's 6-hour job limit (06 / handoff). An SRAM macro stores the same
bits in a dense array that the router treats as one block with a few dozen pins.

### What a macro is

A **macro** is a block someone else already laid out. The flow does not synthesize or place
anything inside it; it only needs:

- **LEF**: the outline and where the pins and blocked layers are, so placement and routing
  can work around it;
- **GDS**: the actual layout, merged into the final chip;
- **Liberty (.lib)**: pin timing per corner, so STA can time paths through it;
- **CDL / SPICE netlist**: for LVS;
- a **Verilog blackbox** (ports only) for synthesis, and a behavioural model for simulation.

IHP has no open SRAM compiler, only a set of fixed macros. `RM_IHPSG13_1P_64x16_c2` is 64 x
16, single port: exactly one engine's IMEM.

### Single port, registered read

The macro has one address bus for both reads and writes. Read data appears the cycle after
the address (a registered read), and holds when no read is enabled. That is the same
contract as the FF IMEM, which the engine already relies on: it addresses the IMEM with the
*next* PC so that IR is always IMEM[PC] with no fetch cycle (03).

Single port means the wrapper has to share the address between the engine's fetch and the
host's program loader:

```
A_ADDR = we ? waddr : raddr      A_WEN = we      A_REN = ~we      A_MEN = 1      A_DLY = 1
```

The host can only write an IMEM while its engine is halted (the caller gates `we`), so a
write never steals a fetch that matters. The one visible difference: in the cycle after a
write, the SRAM's output still holds its previous read, where the FF array would show the
old word at the fetch address. The engine is halted, and the cycle after that both agree
again. The unit test models this difference exactly, and lockstep (which compares every pad
every cycle against the golden model) sees no difference at all.

`A_DLY` selects an internal timing option; IHP's model stops the simulation unless it is 1.
With `IMEM_DEPTH` below 64, the unused high address bits are 0.

---

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| One 64x16 macro per engine | One shared 128x16 macro (doesn't exist); a dual-port macro (`2P_64x32`, wider than needed) | Exact fit; each engine fetches every cycle, so sharing one port would need arbitration | Two macros to place |
| Share the port: write only while halted | Dual-port macro so the host can write while running | The spec already says the host loads a halted engine (isa.md 2) | None for the spec |
| `A_MEN` tied to 1 | Enable only on access | The engine fetches every cycle anyway | None |
| Select with a define (`PEX_SRAM`), FF default | Change the parameter default | Everything that worked keeps working untouched; the FF build stays the fallback | One more switch |
| Use IHP's own models in simulation | Write our own model | The vendor model is what the macro claims to do, including the `A_DLY` check | None (Apache 2.0) |

## Reproduce

```bash
. ./env.sh
cd test/unit && python -m pytest -q -k imem            # FF and SRAM, depth 64 and 32
cd test && make SRAM=yes                               # chip tests with the SRAM (3/3)
cd test/lockstep && PEX_SRAM=1 SEEDS=6 python -m pytest -q   # lockstep with the SRAM
```

`pytest -s -k imem` prints how many reads were checked and how many write-cycle holds the
SRAM had (about 5900 and 1200 per run). The check was mutation-tested once: with `A_REN` tied
to 1 (write-through, so a write cycle shows the new data) the SRAM tests fail.

## Hardening with the macro (branch `sram-gds`)

What is in place, following TinyTapeout/ttihp-cmos5l-sram-example:

| Item | Where |
|---|---|
| LEF, GDS, 3 Liberty corners from IHP-Open-PDK (commit 87d87d8) | `macro/RM_IHPSG13_1P_64x16_c2/` |
| Blackbox for synthesis (skipped in simulation by `SIM`) | `src/sram_bb.v` |
| `MACROS` with both instances, `g_eng[e].u_eng.u_imem.g_sram.u_sram`, at (452.96, 3.78) and (992.48, 3.78), orientation FS | `src/config.json` |
| Power: the `Project.ExtendPowerStripes` step replaces PDN generation | `librelane_plugin_sram_pdn.py`, `odb_stripes.py`, `src/pdn_cfg.tcl` |
| `VERILOG_DEFINES: ["PEX_SRAM"]` selects the SRAM | `src/config.json` |

**Why power needs a plugin.** A CMOS5L tile only gets vertical Metal4 power stripes;
TopMetal1 belongs to the chip-level grid. The SRAM's power pins are Metal4 columns every 11.24
µm across the macro. The plugin moves and adds tile stripes so they land on those columns
(VDD!/VDDARRAY! to VPWR, VSS! to VGND). The flow's own power-grid checker reports
"unconnected" warnings *before* that step runs; the IR-drop report at the end is the one to
trust: "All shapes on net VPWR/VGND are connected", worst drop 0.01 %.

**Instance names.** `MACROS` names must equal the names after Yosys flattens the design.
An `if / else if` generate chain made Yosys add `genblk1.` to the path, so `pex_imem.v` uses
separate `generate if` blocks. Check with
`yosys -p "read_verilog -DPEX_SRAM -sv src/*.v; synth -top tt_um_shadow30812_pex -flatten; select -list t:RM_*"`.

### First run (46371347055): what failed, and the fix

| Problem | Evidence (GDS_logs artifact) | Cause | Fix |
|---|---|---|---|
| 4 routing DRC errors, all "Short" on Metal4 | `45-openroad-detailedrouting/*.drc`: each 0.2 µm wide, exactly the macro height, on top of a macro VDD!/VSS! column | The macro blocks Metal3 completely but Metal4 only partly: signal wires were squeezed into the narrow gaps beside the power columns | `ROUTING_OBSTRUCTIONS`: Metal4 over both macro outlines, so no signal crosses a macro |
| Setup −0.64 ns, slow corner only (40 paths) | `56-openroad-stapostpnr/summary.rpt`, `nom_slow_1p08V_125C/max.rpt` | The macro's clock-to-DOUT is 5.29 ns at 1.08 V / 125 °C (a flop: ~0.5 ns); the path goes on through instruction decode, with a weak `nor4_1` on a long wire | `CLOCK_PERIOD` 27 ns (37 MHz). Typical corner has +9.2 ns |

### Second run (46399120782): one trapped net

Timing passed at 37 MHz (setup +0.70 ns slow corner, +10.8 ns typical; hold +0.11 ns) and
antenna was clean. The router stopped with 4 DRC errors that it could not clear over 64
iterations, all "Short" on Metal3, all one net (`_04671_`, a buffered fanout net).

| Evidence | What it shows |
|---|---|
| `45-openroad-detailedrouting/*.drc` | Shorts 0.2 µm wide, the full macro height (y 3.78 to 68.14), at x 547.2 and 573.6, inside macro 0 |
| The net in `53-openroad-fillinsertion/*.def` | A Metal3 wire runs along y = 3.36, i.e. *under* the macro, from x 452.16 to 547.2, then straight up through the macro on Metal3 |
| Macro LEF `OBS` | Metal3 is blocked over the whole macro, so the router knew this was a short |
| Placed cells with y < 3.78 under the macros | None |

**Cause.** The macros sit at y = 3.78, one standard-cell row above the tile edge. Nothing is
placed in that row, but it is still open to routing, and the Metal4 obstruction from the first
fix started at y = 3.78. The router used the strip as a channel, found the far end walled in
by the macro (Metal3 blocked, Metal4 blocked) and, with no legal exit, crossed the macro.
**Fix.** Obstruct Metal1–3 in the strip under each macro, and start the Metal4 obstruction at
y = 0, so the strip is closed to routing. No cell uses it, so nothing is lost. (Moving the
macros to y = 0 would also close the strip; the obstructions are the smaller change.)

**How to find this kind of short yourself.** Take the net name from the `.drc` file, print its
`ROUTED` segments from the last DEF (`awk '/- NET /{p=1} p; p && /;$/{exit}'`) and list the
ones that fall inside the macro outline. A wire that enters the macro area on a blocked layer
shows where the router ran out of room.

"Pins off the routing grid" warnings (DRT-0418) are expected: the macro's own pin centres
are off the 0.48 µm Metal2 pitch by different amounts, so no placement fixes them; the router
reaches them anyway.

The FF build still runs at 40 MHz; 37 MHz only applies to the SRAM build. Every protocol
divider is set from `f_clk`, so firmware is unaffected; `info.yaml` `clock_hz` says 37 MHz on
the branch.

### To merge

When `gds`, `precheck` and `gl_test` pass on `sram-gds`: merge `main` into it once more,
then merge it into `main`. The FF build stays available: remove `VERILOG_DEFINES` and the
`MACROS` / PDN entries from `src/config.json`, and set `CLOCK_PERIOD` back to 25.
