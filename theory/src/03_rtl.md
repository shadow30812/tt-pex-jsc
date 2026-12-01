# Writing RTL for a chip
<!-- summary: Which Verilog becomes hardware and which does not, registers and resets, why a chip uses one clock and clock enables instead of divided clocks, state machines, FIFOs, parameters and build variants, lint, and generated register files. -->

You already write Verilog. This chapter is about the difference between Verilog that
*simulates* and Verilog that becomes a good chip. In an ASIC a mistake in the RTL is permanent,
so the habits here are stricter than on an FPGA.

## RTL, synthesis and the synthesizable subset

**RTL** (register-transfer level) describes a design as registers and the combinational logic
between them: "on each clock edge, this register takes the value of that expression". It says
nothing about which gates to use. A **synthesis** tool (for PEX, **Yosys**, chapter 6) turns
RTL into a **netlist**: a list of standard cells (chapter 1) and the wires between them.

Verilog is also a simulation language, and much of it has no hardware meaning. The
**synthesizable subset** is the part synthesis understands:

| Synthesizes | Does not synthesize (simulation only) |
|---|---|
| `assign`, `always @(*)`, `always @(posedge clk)` | `#10` delays, `initial` blocks (on an ASIC) |
| `if`, `case`, operators, `for` loops with a constant bound | `$display`, `$finish`, file I/O, `$random` |
| `parameter`, `localparam`, `generate` | `wait`, `forever`, `fork`/`join` |
| Arrays of `reg` (become flip-flops or memory) | Real numbers, `force`/`release` |

> **Pitfall** An `initial` block that gives a register its starting value works in simulation
> and on most FPGAs (the bitstream loads it), but **not on an ASIC**: a flip-flop powers up to
> an unknown value. Every register that matters must be set by a reset, or be written before
> it is read.

## Combinational logic and the inferred latch

In an `always @(*)` block every output must be assigned on every path. If one path leaves an
output unassigned, the output must "remember" its old value, and synthesis builds a
**latch**: a level-sensitive storage element.

```verilog
always @(*) begin
  if (sel) y = a;        // no else: y keeps its value when sel = 0 -> latch
end
```

Latches are legal hardware but almost never intended. They make timing analysis harder
(chapter 4) and are a classic source of glitches. The fix is a default assignment at the top
of the block:

```verilog
always @(*) begin
  y = 1'b0;              // default
  if (sel) y = a;
end
```

> **In PEX** The engine's decoder in `src/pex_engine.v` is one large `always @(*)` that first
> sets every control signal to a default (`illegal = 1'b0`, `blocked = 1'b0`, and so on) and
> then overrides them per opcode. Lint (below) reports any latch, and PEX has none.

## Registers and reset

A register is `always @(posedge clk)` with non-blocking assignments (`<=`). Every register needs
a known starting value, which means a **reset**. There are two styles:

| | Synchronous reset | Asynchronous reset |
|---|---|---|
| Code | `always @(posedge clk) if (rst) q <= 0; else ...` | `always @(posedge clk or posedge rst) if (rst) q <= 0; else ...` |
| Takes effect | At the next clock edge | Immediately |
| Hardware | Ordinary flip-flop with the reset folded into the D logic | Flip-flop with a dedicated reset pin |
| Timing | Reset is just another data input (chapter 4 checks it) | Release must meet "recovery/removal" timing |

Both are common. Either way, the release of reset must be **synchronised** to the clock,
because a reset that releases close to a clock edge can leave some flops reset and others not
(chapter 5 explains why).

> **In PEX** `src/pex_reset_sync.v` takes the board's asynchronous `rst_n` and produces `rst`,
> which asserts immediately and releases two clock edges after `rst_n` rises. Every other flop
> in PEX uses a plain synchronous reset on `rst`. The cell library's flip-flop
> (`sg13cmos5l_dfrbpq_1`) has an asynchronous reset pin anyway; since PEX does not use it,
> synthesis ties it inactive with a `tiehi` cell, which is why the netlist has 1803 `tiehi`
> cells next to 1800 flip-flops (chapter 1).

Not every register needs a reset. Data registers that are always written before being read
(a FIFO's storage, a memory) can skip it, which saves area. Control registers (state, valid
bits, counters, pointers) must have one.

## One clock, and clock enables

The easiest chip to get right has **one clock** driving every flip-flop. The timing tools
(chapter 4) then check every path against one period, and no data ever crosses between
unrelated clocks (chapter 5).

Designs often need things to happen at a slower rate, for example a UART bit every 320 cycles.
The tempting approach is to divide the clock and use the divided signal as a new clock:

```verilog
always @(posedge clk) slow_clk <= ~slow_clk;      // do NOT clock other flops with this
always @(posedge slow_clk) ...
```

On a chip this is a bad idea:

- `slow_clk` comes out of a flip-flop, so its edge is late compared with `clk`. Flops on the
  two clocks are no longer edge-aligned, and timing analysis must treat them as separate
  clocks.
- The clock-tree tool (chapter 6) has to build and balance a second tree.
- Any signal between the two domains needs care (chapter 5).

Instead, keep one clock and generate a **clock enable**: a signal that is 1 for one cycle
whenever the slow event should happen. Flops update only when it is 1:

```verilog
always @(posedge clk)
  if (tick) state <= next_state;      // same clock, updates only on ticks
```

Synthesis turns the enable into a multiplexer in front of the D input (or an enable flop if
the library has one). Everything stays in one clock domain.

> **Note** **Clock gating** (an AND gate on the clock itself, to save power) is the other way
> to slow a flop down. Done naively it produces glitches; real flows use special
> integrated clock-gating cells. PEX does not gate clocks.

> **In PEX** `src/pex_clkdiv.v` is a fractional clock-enable divider. Every cycle it either
> counts down or, at zero, outputs `tick = 1` and reloads `INT - 1`, plus one extra cycle when
> an 8-bit accumulator overflows. So the average tick spacing is `INT + FRAC/256` cycles,
> which is how a 37 MHz clock makes 115200 baud (37,000,000 / 115,200 = 321.18, not an
> integer). Each engine's whole state advances only on its `tick`; the host interface, FIFOs
> and pins still run every cycle.

## State machines

A **finite state machine** (FSM) is a state register plus combinational logic that computes
the next state and the outputs. The standard style keeps the two apart:

```verilog
localparam IDLE = 2'd0, START = 2'd1, DATA = 2'd2, STOP = 2'd3;
reg [1:0] state, state_n;

always @(*) begin                    // next-state logic
  state_n = state;                   // default: stay
  case (state)
    IDLE:  if (go)        state_n = START;
    START:                state_n = DATA;
    DATA:  if (last_bit)  state_n = STOP;
    STOP:                 state_n = IDLE;
  endcase
end

always @(posedge clk)                // state register
  if (rst) state <= IDLE; else state <= state_n;
```

Outputs that depend only on `state` (a **Moore** machine) are glitch-free and easy to time;
outputs that also depend on inputs (**Mealy**) react a cycle sooner but carry input timing
through. Synthesis may re-encode states (binary, one-hot) for speed or area.

A processor is a state machine too, just one whose next state is chosen by an instruction
read from memory. Chapter 9 shows PEX's engine as exactly that.

## FIFOs

A **FIFO** (first in, first out) queue decouples a producer and a consumer that run at
different moments. A synchronous FIFO is a small memory, a write pointer and a read pointer:

- **push**: write `mem[wp]`, increment `wp`;
- **pop**: increment `rp`; the output is `mem[rp]`;
- **empty** when `wp == rp`; **full** when the pointers are equal but one has wrapped once
  more than the other.

The usual trick to tell full from empty is one extra pointer bit: with a depth of 4, pointers
are 3 bits, the low 2 bits index the memory, and `level = wp - rp` ranges 0 to 4.

A **first-word-fall-through** (FWFT) FIFO shows the oldest word on its output as soon as it is
there, without a read request first. It costs nothing extra in a register-based FIFO and saves
the reader a cycle.

> **In PEX** `src/pex_fifo.v` is a 4-deep, 16-bit FWFT FIFO with the extra-MSB pointers. Each
> engine has two: TX (host to engine) and RX (engine to host). A push when full or a pop when
> empty is ignored, so callers must check `full`/`empty`; the engine does this by *blocking*
> (chapter 9).

## Parameters, generate and build variants

A **parameter** makes a module configurable at elaboration time. `generate` blocks use
parameters to include or omit hardware:

```verilog
generate if (HAS_CRC) begin : g_crc
  pex_crc u_crc (...);
end else begin : g_nocrc
  assign crc_result = 16'd0;
end endgenerate
```

**Preprocessor macros** (`` `define``, `` `ifdef``) choose between whole build variants from
the command line, for example `-DPEX_SRAM`. Since one source tree then produces several
different chips, every variant must be built and tested, or one of them will quietly break.

> **In PEX** `src/tt_um_shadow30812_pex.v` maps three macros to parameters:
> `PEX_SRAM` (program memory as an SRAM macro instead of flip-flops, chapter 8),
> `PEX_CODEC` (line codec in both engines) and `PEX_CODEC1` (codec in engine 1 only, CRC in
> engine 0 only, the submitted build). `CODEC_MASK` and `CRC_MASK` have one bit per engine,
> and the engine's `HAS_CRC`/`HAS_CODEC` parameters remove the hardware. The chip tests run
> on four builds (flip-flop, SRAM, SRAM+CODEC1, CODEC), and the flip-flop build is kept
> working as a fallback.

Code that is only for checking, never for the chip, is fenced off the same way:
`` `ifdef FORMAL`` for formal properties (chapter 13) and `` `ifdef SIM`` for simulation
models. `src/pex_clkdiv.v` ends with exactly such a block.

## Thinking in area

On an ASIC every line of RTL costs area, and the cost is not always obvious:

| RTL | Hardware | Rough cost |
|---|---|---|
| `reg [15:0] r;` | 16 flip-flops | Large: a flop is 5 to 8 NAND gates |
| `reg [15:0] mem [0:63];` | 1024 flip-flops plus a 64-way read mux per bit | Very large; consider an SRAM macro (chapter 8) |
| `a + b` (16 bit) | An adder | Moderate |
| `a * b` | A multiplier | Large; PEX has none |
| `x[idx]` with a variable `idx` | A multiplexer tree | Grows with the width of `x` |
| `a == b` | XOR per bit plus a reduction | Small |
| A 24-bit value shifted by a variable amount | A barrel shifter | Large |

Wide multiplexers are the hidden cost in processors: every register a value can come from is
another mux input. PEX's netlist has 1004 `mux2_1` cells and thousands of AND-OR-invert cells,
most of them selecting data.

## Lint

A **linter** reads RTL and warns about code that is legal but probably wrong: width
mismatches (`a[7:0] = b[15:0]`), unused or undriven signals, latches, implicit wires,
combinational loops, case statements without a default. PEX lints with **Verilator**
(`--lint-only -Wall`) and with Yosys.

Two habits remove whole classes of bugs:

- `` `default_nettype none`` at the top of every file. Without it, a misspelled signal name
  silently becomes a new 1-bit wire.
- Explicit widths everywhere (`16'd1`, not `1`), so lint can catch real mismatches.

> **In PEX** Every source file starts with `` `default_nettype none``. The `pex` GitHub
> workflow lints the RTL with Verilator and Yosys on every push (chapter 16), and the Tiny
> Tapeout flow runs Verilator lint as its very first step (chapter 6, step 1).

> **Pitfall** Lint warnings in deliberately unused code (a black box's outputs, a spare bit)
> are switched off locally with `/* verilator lint_off UNUSEDSIGNAL */` and back on after.
> Switching a warning off for the whole design hides the next real bug.

## Generated register files

A chip with a host interface has dozens of registers. Writing the register file, the
documentation and the host driver by hand guarantees that the three drift apart. The usual
answer is a single machine-readable description from which all three are **generated**.

> **In PEX** `docs/regs.yaml` describes every register (address, access type such as `rw`,
> `ro`, `w1c` "write 1 to clear", `w1s` "write 1 to set", reset value, fields).
> `sw/regs/gen.py` turns it into `src/pex_csr.v` (the Verilog register file),
> `docs/regs.md` (the table) and `sw/regs/pex_regs.py` (addresses for Python). The workflow
> fails if a generated file is out of date.

## Summary

- Synthesis turns RTL into cells; only part of Verilog has a hardware meaning, and `initial`
  values do not exist on an ASIC.
- Assign every output on every path of a combinational block, or you get a latch.
- Use one clock; make slow events with clock enables, never with divided clocks.
- FSMs, FIFOs and processors are registers plus next-state logic.
- Parameters and `ifdef` make build variants; each variant must be tested.
- Lint early, use `` `default_nettype none``, and generate anything that must stay
  consistent with the docs.

Next: [Timing](04_timing.md).
