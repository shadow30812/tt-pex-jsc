# Formal verification
<!-- summary: Proving properties for all inputs instead of sampling them: assertions, assumptions and covers, the SAT/SMT idea, bounded model checking, k-induction and invariants, harnesses with free inputs, tracking one word through a FIFO, checking the checks, and PEX's 19 properties, including an ISA retirement checker. -->

Simulation, however random, tries a finite number of input sequences. **Formal verification**
uses mathematics to check a property for **every** possible input sequence. When a proof
passes, there is no input, however unlikely, that breaks the property. When it fails, the tool
returns a **counterexample**: the exact input sequence that breaks it, as a waveform.

## Properties

A **property** is a statement about the design's behaviour over time, written in the HDL
itself. Three kinds:

| Statement | Meaning | Example |
|---|---|---|
| `assert (p);` | p must always hold. The tool tries to break it | `assert (level <= DEPTH);` |
| `assume (p);` | Only consider inputs where p holds. Constrains the environment | `assume (rst);` in the first cycle |
| `cover (p);` | Show me a trace where p happens. Proves p is reachable | `cover (full);` |

Properties are written in **SystemVerilog Assertions** (SVA) or, as in PEX, in **immediate
assertions** inside `always` blocks, often with extra **shadow** logic (counters, copies of
past values) that makes the property easy to state.

```verilog
// F-FIFO-2 (formal/check_fifo.sv): a shadow counter of accepted pushes and pops
always @(posedge clk)
  if (rst || flush) count <= 0;
  else              count <= count + do_push + do_push2 - do_pop;
always @(*) if (f_past_valid && !rst) begin
  assert (level == count);
  assert (full  == (count == DEPTH));
  assert (empty == (count == 0));
end
```

Code like this is fenced in `` `ifdef FORMAL`` (chapter 3), so it never reaches the chip.

## The harness: free inputs

A formal **harness** instantiates the design and leaves its inputs **free**: the solver may set
them to anything, every cycle. Assumptions then remove only illegal input (for example "reset
in the first cycle"). This is the opposite of a testbench: instead of choosing inputs, you say
which inputs are *not* allowed, and the tool tries everything else.

> **Pitfall** Every assumption shrinks what is proven. An assumption that is too strong can
> exclude the very input that breaks the design, or even make the property vacuously true. That
> is why covers and proof mutation exist (below).

## How a solver proves things

The tool translates the design and properties into a large logic formula and hands it to a
**SAT** or **SMT solver**: a program that finds values for variables that make a formula true,
or proves none exist. Modern solvers handle millions of variables. The question asked is:
*is there an input sequence for which some assertion is false?* "No" is a proof; "yes" comes
with the sequence.

## Bounded model checking

**BMC** unrolls the design for *k* clock cycles from reset, making *k* copies of the logic, and
asks the solver for an input sequence of length *k* that violates an assertion.

- If one exists, it is a real bug, reachable from reset in *k* cycles.
- If none exists, the property holds **for the first k cycles only**. A bug that needs
  *k* + 1 cycles is missed.

BMC is excellent at finding bugs quickly, but on its own it proves nothing about cycle
1,000,000.

## k-induction: unbounded proofs

Mathematical induction proves a statement for all *n* by proving a base case and a step. **k-induction**
does the same for cycles:

1. **Base**: BMC shows the property holds for the first *k* cycles from reset.
2. **Step**: for *any* state (not necessarily reachable) in which the property held for *k*
   consecutive cycles, it also holds in cycle *k* + 1.

If both pass, the property holds forever. The difficulty is the step: the solver may start from
an **unreachable** state that satisfies the property for *k* cycles but then breaks it. The step
then fails even though the design is correct.

The fix is to add **invariants**: extra assertions that describe the reachable states more
tightly, for example "the shadow counter equals the FIFO's level" or "the divider's count plus
elapsed cycles equals INT". Writing good invariants is the real work of formal verification, and
each one is itself proven.

> **In PEX** `src/pex_clkdiv.v` ends with exactly such an invariant: cycles elapsed since the
> last tick plus cycles left equals INT, or INT + 1 after an accumulator carry. With it,
> k-induction proves F-DIV-2 (every tick spacing is INT or INT + 1) for **all 65,536 values of
> INT**, which no simulation could cover.

## Tracking one word

Some properties are about *all data*: "every word pushed into the FIFO comes out unchanged and in
order". Stating that for all words at once needs a model of the whole queue. The standard trick
uses two special free values:

- `anyconst`: a value the solver picks once and never changes (which word to track);
- `anyseq`: a value the solver picks freely every cycle (when to push it).

The harness tags one push with the chosen word, counts how many words are in front of it, and
asserts that when the count reaches zero the output equals the tagged word. Because the solver
may pick *any* word at *any* time, proving it for one arbitrary word proves it for all.

> **In PEX** F-FIFO-3 tracks one word through `pex_fifo.v` from either push port and proves it
> comes out unchanged and in order, for depths 2, 4 and 8.

## Checking the checks

A proof can pass because it checks nothing. Two guards:

- **Covers**: each harness covers the interesting case (FIFO full, the tracked word reaching the
  front, a divider gap of INT + 1). An unreachable cover means the assumptions are too tight.
- **Proof mutation**: plant a bug in a scratch copy of the RTL and confirm the proof fails.
  For example, an open-drain pad driving high must fail F-PIN-2, and an off-by-one divider
  reload must fail F-DIV-2.

> **Pitfall** Write properties **from the spec, never from the RTL**. PEX's first F-SPI-4 was
> written from what the RTL did, so it agreed with a real bug (the host bridge popped n + 1 words
> for an n-word read) and passed. Rewritten from `docs/regs.yaml`, it failed on the old RTL
> (`docs/verification.md`, bug 10).

## Tools

PEX uses **SymbiYosys** (`sby`), which reads the Verilog through Yosys and drives SMT solvers
(here **Yices**). Each `.sby` file lists tasks (prove, cover, parameter variants), the depth,
the solver and the files.

```
# formal/fifo.sby (abridged)
[tasks]
d2 prv
d4 prv
d8 prv
cover cvr

[options]
prv: mode prove        # k-induction
prv: depth 12
cvr: mode cover

[engines]
smtbmc yices
```

> **Try it** `cd formal && ./run.sh` runs every proof in about a minute and prints PASS or FAIL
> per file. A failure leaves a counterexample waveform (`.vcd`) under `formal/<name>_<task>/engine_0/`.

## What formal is good for, and what not

| Good fit | Poor fit |
|---|---|
| Control logic, FIFOs, arbiters, protocol bridges | Large datapaths, multipliers, wide arithmetic |
| "Never" properties (no pad driven without an owner) | End-to-end behaviour of a whole processor running a program |
| Exact timing rules (issue on exactly the (D+1)-th tick) | Anything needing millions of cycles to reach |
| Corner cases simulation rarely hits | |

That is why PEX combines formal (blocks and rules) with lockstep simulation (the whole engine
running random programs).

## PEX's properties

All proven unbounded with k-induction unless noted (`guide/07_formal.md` has each in detail):

| Property | Statement |
|---|---|
| F-FIFO-1..3 | Level never exceeds depth; level, full and empty match a shadow count; a tracked word comes out unchanged and in order (depths 2, 4, 8) |
| F-PIN-1 | A pad is driven only by its owner, with the owner's value and direction, one cycle later |
| F-PIN-2 | An open-drain pad never drives high |
| F-PIN-3 | All outputs are 0 in and right after reset |
| F-PIN-4 | Every input reaches the engines exactly 2 cycles late |
| F-DIV-1..2 | First tick on the first enabled cycle; every spacing INT or INT + 1, for all 16-bit INT |
| F-RST-1 | Until the host writes a `PIN_OWNER` register, no pad is driven, whatever else the host and engines do |
| F-SPI-1..4 | The host bridge writes registers, loads programs and pushes FIFO words only on complete words of well-formed frames, with the right address and data, and pops exactly what it sends |
| F-ISS-1..2 | On a real engine with every input free: after a retire with delay D the next attempt comes on exactly the (D+1)-th running tick; a blocked instruction retries on the very next tick |
| F-RET-1..2 | ISA retirement checker: after every retirement, PC, X, Y, ISR, OSR, isr_cnt and FLAG are what the ISA says for that instruction, with any program (BMC, 12 cycles from reset) |
| F-CRC-1 | The CRC unit equals a textbook long-division CRC (BMC, bounded: messages up to 24 bits) |

F-ISS-1 and F-ISS-2 are the formal form of the 1 + D rule from chapter 9: the promise that
makes cycle counting possible is proven, not just tested. F-RET-1 and F-RET-2 are the other
half: *what* each instruction does. Like riscv-formal for RISC-V processors, the checker holds
its own description of every instruction, written from the ISA document, and compares it with
the real engine after each retirement, for any program the solver can invent. Two planted bugs
(an arithmetic instead of logical shift, a decrement only on taken jumps) were caught at
cycle 4.

## Summary

- Formal tools check properties against all input sequences and return counterexamples.
- Properties are asserts, assumes and covers, often with shadow logic.
- BMC finds bugs up to a depth; k-induction with invariants proves properties forever.
- `anyconst`/`anyseq` let one tracked word stand for all words.
- Check the checks with covers and planted bugs, and write properties from the spec.
- PEX checks 19 properties across FIFOs, pins, divider, reset, host bridge, issue timing,
  instruction effects and CRC.

Next: [Serial protocols](14_protocols.md).
