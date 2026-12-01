# Memories and macros
<!-- summary: Ways to store bits on a chip (flip-flops, latches, SRAM), what an SRAM macro is and the views it comes with, black boxes and behavioural models, macro placement, power and routing obstructions, and why PEX moved its program memory into two SRAMs. -->

Every processor needs memory for its program. PEX needs 2 engines × 64 words × 16 bits =
2048 bits. That sounds tiny next to a laptop's gigabytes, but on 8x4 tiles of a 130 nm process
it was the single biggest problem of the project. This chapter explains why, and what a
**macro** is.

## Three ways to store a bit

| Storage | Cell | Size per bit | Read | Notes |
|---|---|---|---|---|
| **Flip-flop** | Standard cell (`dfrbpq_1`) | Largest: tens of transistors | Any number of bits at once, every cycle | Fully synthesisable, any shape |
| **Latch** | Standard cell | About half a flop | Same | Timing is harder (chapter 3) |
| **SRAM** | 6 transistors in a dense custom array | Smallest by far | One word per cycle per port | Comes as a fixed **macro** |

An **SRAM** (static RAM) bit is two cross-coupled inverters (the same storage loop as a latch,
chapter 5) plus two access transistors, laid out by hand into a dense grid. Around the grid sit
the **periphery**: address decoders, **sense amplifiers** that detect the tiny signal from a
bit cell, write drivers and control logic. The periphery is a fixed cost, so SRAM is most
efficient for large memories; for a few dozen bits, flops can win.

## The cost of memory in flip-flops

A memory written as a Verilog array

```verilog
reg [15:0] mem [0:63];
always @(posedge clk) if (we) mem[waddr] <= wdata;
always @(posedge clk) q <= mem[raddr];
```

synthesises to:

- 64 × 16 = **1024 flip-flops**, each with an enable from an address decoder;
- a **64-to-1 multiplexer for each of the 16 output bits**, about 63 `mux2` equivalents per
  bit, around a thousand mux cells;
- **wires** from every one of the 1024 flops to the read mux, spread over the area the flops
  occupy.

The wires are the real problem. Chapter 6 showed that routing capacity, not cell area, limits a
TT design. A flip-flop memory is a dense knot of short wires converging into a mux tree.

> **In PEX** In the first build, about 2000 of the chip's 3800 flip-flops were the two program
> memories. Routing took 3 to 4.5 hours and detailed routing did not finish within
> GitHub's 6-hour job limit. Halving the memory to 32 words routed green in under 4 hours,
> which proved the memory was the cause (`guide/06_hardening.md`).

## Macros

A **macro** (or **hard macro**, **IP block**) is a pre-made layout that the flow places as one
unit instead of building from standard cells. SRAMs, analog blocks, PLLs and I/O pads are
macros. The flow cannot look inside it; it only knows the macro's **views**:

| View | Format | Used for |
|---|---|---|
| **Layout** | GDS | Merged into the final chip GDS |
| **Abstract** | LEF | Outline, pin positions, and **obstructions** (areas the router must avoid) |
| **Timing** | Liberty, one per corner | STA: setup and hold of the inputs, clock-to-out of the outputs |
| **Simulation model** | Verilog (behavioural) | RTL and gate-level simulation |
| **Black-box declaration** | Verilog module with ports only | Synthesis and lint |

> **In PEX** The macro is IHP's `RM_IHPSG13_1P_64x16_c2`: single port ("1P"), 64 words of 16
> bits, 236.8 × 64.36 µm. Its LEF, GDS and slow, typical and fast Liberty files are in
> `macro/RM_IHPSG13_1P_64x16_c2/`; IHP's behavioural Verilog is in `test/ip/ihp_sram/`, and
> `src/sram_bb.v` is the black box for synthesis.

### Black boxes and behavioural models

Synthesis must not try to build the SRAM out of cells, so it is given a module with ports
and no body, marked `(* blackbox *)`. Simulation needs the opposite: something that behaves
like the SRAM. IHP supplies a **behavioural model**, Verilog that stores data in an array and
reproduces the macro's timing rules (it even stops the simulation if a control pin is used in
an unsupported way).

The two must never both be compiled. PEX selects with a macro: `src/sram_bb.v` is wrapped in
`` `ifndef SIM``, and the test Makefile defines `SIM` and adds IHP's model.

> **Pitfall** A behavioural model written by the project itself would only check that the
> design agrees with the author's belief about the SRAM. PEX uses the vendor's model so the
> SRAM's real rules (for example `A_DLY` must be 1, read and write cannot share a cycle) are
> enforced in every simulation (`guide/08_sram.md`).

### Single port, registered read

A **single-port** SRAM has one address port: each cycle it either reads or writes, not both.
Its read is **registered**: the address is captured at the clock edge and the data appears
after the clock-to-out delay, so `DOUT` in cycle *c* + 1 is the word addressed in cycle *c*.

> **In PEX** `src/pex_imem.v` wraps both implementations behind one interface with a
> one-cycle registered read. The engine drives the read address with its *next* PC, so the
> registered output is always the current instruction: fetch needs no extra cycle and jumps
> are free (chapter 9). Writes happen only while the engine is halted (the host loads programs),
> so the single port never has to read and write at once when it matters.

### Timing

From STA's point of view the macro is a big flip-flop with unusual numbers. Its Liberty file
gives setup and hold times on `A_ADDR`, `A_DIN` and the enables relative to `A_CLK`, and a
**clock-to-out** on `A_DOUT`.

> **In PEX** `A_DOUT` has 5.29 ns clock-to-out at the slow corner (a flop has about 0.5 ns).
> That is why the SRAM build runs at 27 ns (37 MHz) instead of 25 ns, and why the worst path
> in chapter 4 starts at the SRAM.

## Placing a macro

Macros are placed by hand (or by a macro placer) before standard cells, because their size and
pin positions shape everything around them. Rules of thumb:

- put pins **facing the logic** they connect to;
- keep macros near the **edges** so they do not split the core into regions wires must go
  around;
- leave a **halo** (keep-out ring) so cells do not crowd the pins;
- align the macro's **power pins** with the power grid.

> **In PEX** Both SRAMs sit on the bottom edge, one in each corner, flipped so their pins face
> up into the logic. Placing them mid-die forced horizontal wires to cross them, which caused
> every routing failure of runs 2 to 4; placing them near the I/O pins (left) concentrated
> wiring and failed worse; the corners left the middle free and gave the best timing
> (chapter 6).

## Power for a macro

A macro has its own power pins, often more than one supply. They must be connected to the
chip's power grid, which normally only knows about standard-cell rows.

> **In PEX** The SRAM has `VDD!` (periphery), `VDDARRAY!` (bit-cell array) and `VSS!`.
> `PDN_MACRO_CONNECTIONS` in `src/config.json` names which grid nets each connects to. The stock
> grid generator does not reach the macro's power pins, so `librelane_plugin_sram_pdn.py` adds
> a flow step (`Project.ExtendPowerStripes`) that extends the vertical Metal4 stripes down
> onto them, and the stripe pitch (44.96 µm = 4 × 11.24 µm) matches the macro's internal
> power columns. This follows Tiny Tapeout's SRAM example design.

## Routing obstructions

The router normally treats the macro's LEF obstructions as blocked. Sometimes you need extra
blockages: the macro uses Metal4 internally in places the LEF does not fully describe, or you
do not want signal wires passing over a sensitive area.

> **In PEX** `ROUTING_OBSTRUCTIONS` in `src/config.json` blocks Metal4 over each macro
> (3.36 to 240.16 µm wide, 0 to 68.14 µm high) and Metal1–3 in the thin strip below it.
> Without it, the second SRAM run had 4 Metal4 shorts against the macro. Metal3 remains open
> over the macro, so horizontal wires can still cross it.

## Choosing: flops or SRAM

| | Flip-flop memory | SRAM macro |
|---|---|---|
| Area for 1024 bits | Large, plus a read mux and congested wiring | One block, 15,240 µm², a few dozen pins |
| Timing | Fast (0.5 ns clock-to-Q), but a long mux tree | 5.3 ns clock-to-out |
| Flow complexity | None | Views, placement, power plugin, obstructions |
| Reads per cycle | Any | One |
| Risk | Low, always buildable | Depends on the macro and its integration |

> **In PEX** Both are kept. The submitted build uses the SRAM; the flip-flop build is
> configured in `guide/config_ff.json` and is still tested on every change, as the fallback if
> the SRAM build ever broke (`guide/08_sram.md`, "Switching back to flip-flops").

## Summary

- Flip-flop memory costs flops, a large read mux and, above all, wiring.
- An SRAM macro is a dense, pre-made layout delivered as views: GDS, LEF, Liberty, a
  behavioural model and a black box.
- Macros are placed by hand, need their power pins connected to the grid and sometimes need
  routing obstructions.
- PEX's program memory moved from 2048 flip-flops to two SRAM macros in the bottom corners,
  trading 2 ns of clock period for a chip that routes.

Next: [Processors and the PEX engine](09_processor.md).
