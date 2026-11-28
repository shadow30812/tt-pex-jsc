# 07 Formal verification

| File | Checks |
|---|---|
| `formal/fifo.sby`, `check_fifo.sv`, and the `ifdef FORMAL` block in `src/pex_fifo.v` | F-FIFO-1..3 at depths 2, 4, 8 |
| `formal/pins.sby`, `check_pins.sv` | F-PIN-1..4 (2 engines) |
| `formal/clkdiv.sby`, `check_clkdiv.sv`, and the `ifdef FORMAL` block in `src/pex_clkdiv.v` | F-DIV-1..2 |
| `formal/run.sh` | Runs all three; CI job `formal` runs it on every push |

---

## Theory

### Simulation samples, formal proves

A simulation checks the inputs it is given. A **formal** tool turns the design and a property
into a logic problem and asks a solver: *is there any input sequence at all that breaks
this?* If the answer is no, the property holds for every input, including ones no testbench
would think of. If yes, the tool returns that input sequence as a waveform (a
counterexample).

Properties are ordinary Verilog: `assert (x)` must always hold, `assume (x)` restricts the
inputs (here only "start in reset"), and `cover (x)` asks the tool to *show* that x can
happen.

### BMC and k-induction

**Bounded model checking (BMC)** unrolls the design for k cycles from reset and searches
every input sequence of that length. It finds any bug that shows up within k cycles, but on
its own it proves nothing about cycle k + 1.

**k-induction** proves the property for *all* time. The base case is a BMC: the property
holds for the first k cycles. The induction step: take *any* state, reachable or not, where
the property held for k cycles in a row; show it still holds on the next cycle. If both
succeed, it holds forever. SymbiYosys `mode prove` does both.

The catch is in "any state, reachable or not". The induction step often fails on a state
the design can never actually reach. The fix is to assert more about the internal state
(an **invariant**) so those states are excluded. The first FIFO data proof failed exactly
like this: the solver started from a state where the tracked word was "in" the FIFO but its
memory slot held something else. Adding `mem[rp + ahead] == tag` closed it. That is why
some properties sit inside the RTL files under `ifdef FORMAL`: they need internal state
(`mem`, `rp`, `cnt`). Synthesis, lint and simulation never define `FORMAL`.

### Checking the checks

A proof can pass because it checks nothing: an assumption that is too strong, or a condition
that is never true. Two guards:

- **cover**: each harness covers the interesting case (FIFO full, tracked word at the back,
  a divider gap of INT + 1). If a cover is unreachable, the assumptions are too tight.
- **mutation**: plant a bug and the proof must fail. Done once for each new proof (a scratch
  copy of the RTL, never the real file): open drain driving its value high fails F-PIN-2 at
  cycle 2, and an off-by-one divider reload fails F-DIV-2 at cycle 2.

### Tracking one word through a FIFO

Proving "every word comes out in order" for all words at once is hard. The standard trick:
let the solver choose *one* word (`anyconst` tag) and *one* moment to push it (`anyseq`).
Then prove that word comes out unchanged after exactly the words that were in front of it.
Because the solver may choose any word at any time, this covers every word.

---

## Properties

| ID | Property | Mode | Result |
|---|---|---|---|
| F-FIFO-1 | level ≤ DEPTH | prove | holds, depths 2/4/8 |
| F-FIFO-2 | level, full, empty match a shadow counter of accepted pushes and pops | prove | holds |
| F-FIFO-3 | a tracked word comes out unchanged and in order (with the slot invariant) | prove | holds |
| F-PIN-1 | a uio pad is driven only if its pin has an owner, and then only with the owner's value and direction (after inversion), one cycle later | prove | holds |
| F-PIN-2 | an open-drain pad never drives high, and pulls low exactly when its owner wrote 0 | prove | holds |
| F-PIN-3 | all outputs are 0 in and right after reset | prove | holds |
| F-PIN-4 | without loopback, every uio and ui input reaches `gpio_in` exactly 2 cycles late | prove | holds |
| F-DIV-1 | the first tick comes on the first enabled cycle after reset or restart | prove | holds |
| F-DIV-2 | with INT and FRAC unchanged, every tick spacing is INT or INT + 1 enabled cycles, exactly INT when FRAC = 0, for all 16-bit INT | prove | holds |

Each runs in about a second.

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Prove small blocks completely | Formal on the whole chip | The whole chip (2 engines, 64-word IMEMs) is far too big for induction; the blocks hold the properties that matter most for safety (pads) and timing (divider) | Engine behaviour relies on simulation (unit, lockstep, protocol tests) |
| k-induction (`prove`) | BMC only | Unbounded result, not "no bug in 12 cycles" | Needs invariants, written next to the state |
| Registered copies of inputs instead of `$past` | `$past` | Yosys allows `$past` only in clocked blocks | A few lines per harness |
| yices solver | boolector, bitwuzla, z3 | Fast on these sizes; all four are installed | None |

## Reproduce

```bash
. ./env.sh
sh formal/run.sh                     # fifo: PASS  pins: PASS  clkdiv: PASS
cd formal && sby -f pins.sby         # one proof with the full log; output in formal/pins/
```

A failing proof leaves a counterexample in `formal/<name>*/engine_0/trace*.vcd`; open it in
GTKWave.

Don't name a harness file `<sby name>_*`: sby makes `<sby name>_<task>/` output directories,
and a cleanup with `rm -rf fifo_*` once deleted the harness along with them. The harnesses
are named `check_*.sv` for this reason.

## Next

Possible additions after submission: the host SPI bridge never writes a register from an
aborted frame; a bounded check of one engine with a small IMEM (side effects only on retire).
