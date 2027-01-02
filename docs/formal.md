# Formal verification

[v1.14](v1.14.md) adds a [bounded schedule check](../duel/bound/README.md) for a specific serial dispatcher class. A 57-word program outside that class meets all 42 deadlines. The Lean theorem count remains 22.

[v1.13](v1.13.md) adds a wire compiler, standalone binary certificates, three Lean lemmas and a public draw. Run `make wire-challenge` for the quick replay.

[Lean 4 proofs](../formal/lean/README.md) compare the extracted divider and four-entry FIFO against independent word-level specifications. Additional theorems check one CRC step, queue bounds, pin ownership, open-drain safety and the SYNC barrier in both engine configurations. The FIFO occupancy proof uses induction over arbitrary runs. The existing SymbiYosys checks below cover additional blocks and FIFO depths.

| File | Checks |
| --- | --- |
| `formal/fifo.sby`, `check_fifo.sv`, and the `ifdef FORMAL` block in `src/pex_fifo.v` | F-FIFO-1..3 at depths 2, 4, 8 |
| `formal/pins.sby`, `check_pins.sv` | F-PIN-1..4 (2 engines) |
| `formal/clkdiv.sby`, `check_clkdiv.sv`, and the `ifdef FORMAL` block in `src/pex_clkdiv.v` | F-DIV-1..2 |
| `formal/rst.sby`, `check_rst.sv` | F-RST-1: the real register file driving the real pin block |
| `formal/spi.sby`, `check_spi.sv`, and the `ifdef FORMAL` state port of `src/pex_host_spi.v` | F-SPI-1..4: the host bridge acts only on complete words of well-formed frames |
| `formal/iss.sby`, `check_iss.sv`, and the `ifdef FORMAL` issue port of `src/pex_engine.v` | F-ISS-1..2: issue timing of one real engine |
| `formal/ret.sby`, `check_ret.sv` | F-RET-1..2: ISA retirement checker, every retirement of one real engine against isa.md section 5 (BMC; run by hand, below) |
| `formal/crc.sby`, `check_crc.sv` | F-CRC-1: the CRC unit against a long-division spec, every preset and a free 32-bit configuration |
| `formal/run.sh` | Runs fifo, pins, clkdiv, rst, spi, iss; CI job `formal` runs it on every push (crc and ret are run by hand, below) |

---

## Checking the checks

A proof can pass because it checks nothing: an assumption that is too strong, or a condition
that is never true. Two guards:

- **cover**: each harness covers the interesting case (FIFO full, tracked word at the back,
  a divider gap of INT + 1). If a cover is unreachable, the assumptions are too tight.
- **mutation**: plant a bug and the proof must fail. Done once for each new proof (a scratch
  copy of the RTL, never the real file): open drain driving its value high fails F-PIN-2 at
  cycle 2, and an off-by-one divider reload fails F-DIV-2 at cycle 2.

## Properties

| ID | Property | Mode | Result |
| --- | --- | --- | --- |
| F-FIFO-1 | level ≤ DEPTH | prove | holds, depths 2/4/8 |
| F-FIFO-2 | level, full, empty match a shadow counter of accepted pushes (both ports: `push`, then `push2` if there is room after the edge's pop and push) and pops | prove | holds; cover reaches a pop and both pushes in one edge |
| F-FIFO-3 | a tracked word, from either port, comes out unchanged and in order (with the slot invariant) | prove | holds |
| F-PIN-1 | a uio pad is driven only if its pin has an owner, and then only with the owner's value and direction (after inversion), one cycle later | prove | holds |
| F-PIN-2 | an open-drain pad never drives high, and pulls low exactly when its owner wrote 0 | prove | holds |
| F-PIN-3 | all outputs are 0 in and right after reset | prove | holds |
| F-PIN-4 | without loopback, every uio and ui input reaches `gpio_in` exactly 2 cycles late | prove | holds |
| F-DIV-1 | the first tick comes on the first enabled cycle after reset or restart | prove | holds |
| F-DIV-2 | with INT and FRAC unchanged, every tick spacing is INT or INT + 1 enabled cycles, exactly INT when FRAC = 0, for all 16-bit INT | prove | holds |
| F-RST-1 | from reset until the host writes a PIN_OWNER register, every owner is "nobody", no uio pad is enabled or driven, and every protocol output is 0, whatever else the host writes (GPIO_OE, PIN_OD, PIN_INV, loopback) and whatever the engines output | prove | holds |
| F-SPI-1 | a register write happens exactly one cycle after the last bit of each data word of a `0x40` frame, with that word and address = start + word index | prove | holds |
| F-SPI-2 | the same for program loads (`0x80`\|e<<4, e < 2), and only while the engine is halted; a refused word sets err and does not advance the load address | prove | holds |
| F-SPI-3 | the same for TX FIFO pushes (`0xC0`\|e<<4), and only when the FIFO has room | prove | holds |
| F-ISS-1 | after an instruction retires with delay D, the engine attempts its successor on exactly the (D+1)-th tick on which it is running, and on none before (a halt pauses the count) | prove | holds |
| F-ISS-2 | after a blocked attempt, the same instruction is attempted again on the very next running tick, so it completes on the first tick its condition holds | prove | holds |
| F-SPI-4 | RX FIFO (`0xC8`\|e<<4): a frame that reads n words pops exactly n. Each word is popped when the host clocks its first bit, and only if the FIFO was not empty when that word was put on MISO | prove | holds (rewritten 2026-11-30: the first version followed the RTL, which popped n + 1, and passed) |
| F-RET-1 | when an instruction retires, the next cycle's PC, X, Y, ISR, OSR, isr_cnt and FLAG equal isa.md section 5 for JMP, JMPF, SET, LDX, LDY, ALU, MOV (register sources), IN (register sources, autopush off), OUT (autopull off), IRQ, TMR and SYS; registers the instruction does not name keep their values | BMC | holds to depth 12 from reset, any program and every input free (2026-12-01) |
| F-RET-2 | in a cycle with no retirement, host register write or restart, none of those registers changes | BMC | holds to depth 12; covers reach every checked class at step 4 |
| F-CRC-1 | the CRC unit's result and residue check equal a long-division CRC spec, for every message fed in any split into 1–16-bit pieces, with init, preset and config changes at any time | BMC | holds: presets 0, 1, 2, 4, 5 for messages up to 24 bits (depth 30); preset 3 (CRC-15) up to 16 bits (depth 22); free 32-bit config (messages up to 10 bits): no counterexample through step 12, the solver did not finish step 13 within the hour (2026-11-30) |

The six block harnesses cover 16 named properties by induction. The two retirement properties and the CRC property use the bounds in the table.

### Host frames: predicting every strobe from the bits

`check_spi.sv` gives the bridge completely free pads: SCK, CS_N and MOSI can change on any
cycle, frames can stop after any bit, commands can be garbage. The harness has its own copy
of the spec's sampling rule (two-flop synchronizer, a bit on each detected SCK rise while CS_N
is low) and rebuilds the frame: bit count, command byte, address byte, the last 16 bits, words
done. From that alone it predicts, for the next cycle, whether there must be a register write,
program load, TX push or RX pop, and with which address and data. The assertions say the
bridge does *exactly* that, so nothing happens on a cut frame or a bad command.

k-induction needs to know that the bridge's internal state (byte counter, frame state, address)
agrees with the harness's view. Those internals are not ports, so `pex_host_spi.v` has a
`f_state` output that exists only under `ifdef FORMAL`; the invariants compare it with the
harness. Synthesis and simulation never see it.

The proof found one point the spec does not settle: when a program-load word is refused
(engine running), the load address does not advance, so later words land one address
lower than "start + word index". This is harmless (the frame already reports err) and the
property states the RTL's behaviour.

**Mutation check.** A bridge that strobes a register write when CS_N rises mid-word fails
induction, and BMC from reset finds the real trace (an aborted `0x40` frame) at depth 60.
The same check on F-RST-1: removing the reset of one PIN_OWNER register fails the base case
at once.

### Issue timing on the whole engine

`check_iss.sv` uses the real `pex_engine` (4-word IMEM, FIFOs of 2, no CRC) with *every*
input free: the host can load any program, change the divider and the side-set split, halt,
step, set breakpoints and write registers whenever it likes; pins, FIFOs, IRQ flags and the
barrier do anything. The harness only watches five signals (tick, running, attempt, retire,
blocked) plus the delay counter and PC, through an `ifdef FORMAL` port. After a retire it
counts down D running ticks itself; after a blocked attempt it expects a retry on the next
running tick at the same PC. A restart or host PC write ends tracking (both reset the timing
by design). It proves in about 4 s, because the invariant "harness count = delay counter"
makes the induction one step deep.

**Mutation check.** Two mutants, both caught by BMC from reset: a delay counter that also
counts while the engine is halted (F-ISS-1), and a blocked attempt that costs one extra tick
(F-ISS-2).

### ISA retirement checker

`check_ret.sv` is the formal counterpart of the lockstep tests, in the style of
riscv-formal: for every instruction that retires, it computes what isa.md section 5 says the
registers must become and compares that with the engine one cycle later. The expected
effects are written from the spec, not from the RTL (an `always @(*)` case on the opcode, one
branch per section of isa.md). The engine (64-word FF IMEM, FIFOs of 2, no CRC, no codec) is
seen only from outside, with no new RTL port: the checker keeps a shadow copy of every program
word the host writes and reads the instruction from it, takes `retire` and PC from the
existing issue port, and reads X, Y, ISR, OSR, isr_cnt and FLAG through the host read ports
(`FIFO_STAT` for the last two). Everything else is free: any program, configuration, pins,
FIFOs, IRQ flags, host writes, halt, step, breakpoints and restart.

What is checked (F-RET-1): JMP (all four conditions, the decrement on `x--`/`y--` whether or
not the jump is taken), JMPF (Y = 0, X != Y, pin, FLAG), SET to X, Y and FLAG, LDX, LDY, all
eight ALU operations with FLAG, MOV from X, Y, zero, ISR and OSR with all four operations into
every destination, IN from those sources with left and right shifts and isr_cnt saturation,
OUT into every destination with left and right shifts, and IRQ, TMR and SYS for "PC moves on,
registers unchanged", including the wrap rule of section 4.3. F-RET-2: with no retirement, no
host register write and no restart, no register changes. Not checked: WAIT and PUSH/PULL
(their FLAG depends on timer and FIFO state the checker cannot see), pin and STATUS sources,
autopush and autopull, and osr_cnt (not visible from outside; the lockstep tests compare it
on every retirement).

It is a bounded check from reset, not a proof: the shadow program and the engine's IMEM agree
only on reachable states, so induction would need an invariant across the two memories. Depth
12 covers a program load, a start and several retirements of any instructions; it takes about
25 minutes (24 min on the laptop, 2026-12-01). One assumption models the host bridge: the engine is not started in the cycle
right after a program word is written (the bridge needs a whole SPI frame for that).

**Not vacuous.** `sby -f ret.sby cvr` reaches a checked retirement of every class (JMP taken
and not taken, JMPF taken, IN, OUT, MOV, SET, LDX, ALU, SYS) at step 4, in 7 s. A first
version with one cover for five classes at once needed about 12 steps and did not finish step
11 within 50 minutes; one cover per class is the better design.

**Mutation check.** Two planted bugs, both caught at step 4: an ALU right shift that is
arithmetic instead of logical, and `jmp x--` that decrements only when the jump is taken
(isa.md D5 says always). The first run also caught a bug in the checker itself (a 5-bit
`isr_cnt + n` that wrapped at 32), which is why a counterexample is always read before
blaming the RTL.

### CRC: a textbook spec instead of a second LFSR

`check_crc.sv` does not copy the unit's shift-register step. It keeps the message bits the
harness has fed since the last `crc init` and computes the CRC the textbook way: the
remainder of (INIT · x^n + M(x) · x^W) divided by G(x) = x^W + POLY, by long division over
GF(2). Then it applies refout and XOROUT and compares with the unit's `result` and `match`
outputs. The pieces fed (1–16 bits at a time, up to the queue's room) are free, and so are
init, preset and config writes.

A variable width W made the solver build barrel shifters and never finish, so there is one
run per configuration with W constant: presets 0–5 (the harness also checks that the preset
loaded the table's W, POLY and flags), and a 32-bit custom configuration with POLY, refout,
init and XOROUT free. This is BMC, not a proof for all message lengths: the bounds are the
longest messages that finish on a laptop in about 20 minutes per task. CRC-15 and the 32-bit
case are slower (more state bits), so their messages are shorter. Covers show a full message
is consumed (`p1_cvr` at step 27, `w32_cvr` at step 13).

The free 32-bit case is the hardest: with POLY, refout, init and XOROUT all free the solver
has 32-bit polynomial arithmetic in every step. With messages up to 10 bits and depth 14 it
checked steps 0–12 without a counterexample, then ran out of the hour (2026-11-30). That is a
weaker result than the presets: every 32-bit configuration is correct for all inputs the
harness can produce in 12 cycles. There is no CRC-32 preset (isa.md 11), so for a 32-bit
CRC this bound, plus the published check values in the model tests, is the evidence.

The table's published check values ("123456789" → 0x29B1 for CCITT and so on) are checked
separately by script and by the model tests; this proof adds every other message up to the
bound, in every split.

Run by hand, not in CI (about 1.5 h for all tasks, 4 in parallel): `cd formal && sby -f crc.sby`.

## Design choices

| Choice | Alternatives | Why | Cost |
| --- | --- | --- | --- |
| Prove small blocks completely | Formal on the whole chip | The whole chip (2 engines, 64-word IMEMs) is far too big for induction; the blocks hold the properties that matter most for safety (pads) and timing (divider) | Engine behaviour relies on simulation (unit, lockstep, protocol tests) |
| k-induction (`prove`) | BMC only | Unbounded result, not "no bug in 12 cycles" | Needs invariants, written next to the state |
| Registered copies of inputs instead of `$past` | `$past` | Yosys allows `$past` only in clocked blocks | A few lines per harness |
| yices solver | boolector, bitwuzla, z3 | Fast on these sizes; all four are installed | None |

## Reproduce

```bash
. ./env.sh
sh formal/run.sh                     # fifo, pins, clkdiv, rst, spi, iss: PASS (about 1 min)
(cd formal && sby -f ret.sby bmc)      # ISA retirement checker, depth 12 (about 25 min)
(cd formal && sby -f pins.sby)         # one proof with the full log; output in formal/pins/
```

A failing proof leaves a counterexample in `formal/<name>*/engine_0/trace*.vcd`; open it in
GTKWave.

Don't name a harness file `<sby name>_*`: sby makes `<sby name>_<task>/` output directories,
and a cleanup with `rm -rf fifo_*` once deleted the harness along with them. The harnesses
are named `check_*.sv` for this reason.

## UART display deadlines

Run `python3 tools/autonomy/display_proof.py` with Yosys 0.33 and the
Python assembler available. The [harness](../tools/autonomy/display_proof.py)
assembles the two actual images each time. Each check uses one engine with
16-word FF instruction storage, a four-word FIFO and one clock per tick.
CRC and codec hardware are excluded. Unused inputs are tied low. The tests
load the program while halted, then release the engine.

* For input, start an 8N1 frame at tick 16. Hold each data bit for eight
  ticks. For all 256 bytes and either sampled stop value, require exactly
  one chain push at tick 93 with the byte in the high half for a good stop.
  A bad stop must produce no push and assert IRQ 0 at tick 94. The sink
  has space. The bounded check runs 101 steps.
* For output, supply a single arbitrary byte at tick 16. Check direction,
  LOAD, clock and DIN against register 1 followed by the byte. LOAD must
  return high at tick 86. The bounded check runs 93 steps.

Each negative control moves a required event one tick later. Yosys must
find a counterexample in both cases. These separate checks do not prove
the dual-engine queue never fills. The [physical pin tests](host-independence.md)
exercise the actual dividers and the SRAM build in simulation.

## Synthesis to routed logic

The [comparison script](../tools/autonomy/route_equiv.py) takes two
netlists from the same [50 MHz run](https://github.com/shadow30812/tt-pex-jsc/actions/runs/52060174204).
It pairs 1,800 flip-flops and two SRAM instances by name and type.
It gives the two circuits identical symbolic primary inputs and present
state, including all memory outputs. It compares 5,478 bits comprising
the flip-flop data, reset and clock pins, SRAM inputs and chip outputs.
The standard-cell functions come from the pinned IHP Liberty file.
Filler, decoupling and antenna cells have no logic outputs.

Yosys 0.33 proved the two combinational functions equal. Inverting
`_46179_/D` in a temporary copy produced a counterexample. This covers
buffering, cell resizing and routing changes after synthesis. The RTL
translation, memory internals, propagation delays and analog behavior
remain outside the comparison.

Extract the GDS_logs artifact. Set RUN to its runs/wokwi folder and LIB
to the slow standard-cell Liberty file. The SHA-256 digests used here are
listed below.

```sh
python3 tools/autonomy/route_equiv.py "$RUN" "$LIB"
python3 tools/autonomy/route_equiv.py "$RUN" "$LIB" --negative-control
```

| Input | SHA-256 |
| --- | --- |
| Synthesis | `0c39e9d74e1606ec13f54fa9b94db8014846e660cadc9f18a8ae07c4b99fe64e` |
| Routed | `a9d249cb5790de1627e06834f977f7d91934c819e6bb67f1d5dd308089dcf9dd` |
| Liberty | `3ee222c580ba33acb2131ac2bf224ff8ee9700751835b73aaec72b670bb31d3c` |

## Coupled UART and display

Run `python tools/autonomy/display_proof.py --chain` with Yosys 0.33.
The 168-step SAT check connects the two RTL engines through the four-word
TX FIFO, including its full signal. It loads the firmware through the
program ports. For every byte with a valid stop, E0 pushes at age 93.
E1 lowers LOAD at 96, outputs the 16-bit register write from 97 to 160
and raises LOAD at 163. A missing stop raises the framing IRQ at 94 and
leaves LOAD high. Moving the expected rising edge one tick later produced
a counterexample.

The model starts empty and admits one frame. It uses 16-word FF instruction
memories, unit dividers, no CRC or codec and a direct synchronized input.
It checks the engine outputs before pad routing. The [pin tests](held-out.md#results)
compare selected RTL, synthesis and route executions. The state correspondence check below covers the logic between registers.

## RTL to synthesis

[The state comparison](../tools/autonomy/rtl_equiv.py) uses the SRAM and
engine-1 codec defines and the exact synthesis and Liberty hashes above.
Yosys 0.33 lowers the RTL to simple gates without ABC. It leaves the two
SRAM instances as black boxes. The checker pairs 1,792 flip-flops by name.
The other eight are FIFO read-address bits. Their pointer connections
identify the proposed mapping, which must also pass the proof.

For each corresponding state, pad input and SRAM read value, the check
compares 5,478 outputs. These include D, clock and reset for 1,800 flip-flops,
the SRAM inputs and the top-level outputs. Each of the 22 internal RTL
unknowns is a separate free Boolean input. The proof makes no traffic
assumptions. Yosys SAT and Berkeley ABC CEC both found the functions equal.
Both detected a temporary change connecting the first D input to its Q.
ABC identified cut_0_D.

Together with the synthesis-to-route result this establishes one-step
logic equivalence at matched state boundaries. It assumes the paired
state starts equal and both memories return equal values. It does not
prove the memory macros, power-up behavior, physical delays or analog
behavior. Both solvers use the same correspondence and Yosys front end.

Use the same RUN and LIB as above. Repeat with the optional ABC executable
to check the generated BLIF networks. The tested ABC build was 70cb339.

```sh
python3 tools/autonomy/rtl_equiv.py "$RUN" "$LIB"
python3 tools/autonomy/rtl_equiv.py "$RUN" "$LIB" --negative-control
python3 tools/autonomy/rtl_equiv.py "$RUN" "$LIB" --abc "$ABC"
python3 tools/autonomy/rtl_equiv.py "$RUN" "$LIB" --abc "$ABC" --negative-control
```
