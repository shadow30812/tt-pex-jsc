# Coverage and mutation testing
<!-- summary: How to measure how good a test suite is: code coverage (line, branch, toggle), functional coverage, what coverage cannot tell you, mutation testing with killed, survived, stillborn and equivalent mutants, and PEX's real numbers, including the gaps they exposed. -->

Tests passing tells you the design did nothing wrong *in the situations the tests created*. It
says nothing about the situations they never created. Two measurements estimate how much the
tests actually check: **coverage** (did the tests reach this part of the design?) and **mutation
testing** (would the tests notice if this part were wrong?).

## Code coverage

The simulator counts, while the tests run, which parts of the RTL were exercised:

| Kind | Counts | A gap means |
|---|---|---|
| **Line** (statement) | Each line or statement executed | Code never run by any test |
| **Branch** | Each side of every `if` and each `case` item taken | A condition that was never true (or never false) |
| **Toggle** | Each bit of each signal going 0→1 and 1→0 | A bit stuck at one value in every test (e.g. high address bits never used) |
| **Expression / condition** | Each term of a complex condition deciding the outcome | `a && b` only ever tested with `a` false |
| **FSM** | Each state and transition visited | A state machine path never taken |

Coverage is reported as hit / total per file. It is cheap to collect (Verilator does it with a
compile flag) and good at pointing at **dead areas**: whole features no test touches.

> **In PEX** Verilator line, branch and toggle coverage over the chip tests and the lockstep
> regressions together (`PEX_COVERAGE=<dir>`, summarised by `test/coverage/summarize.py`):
>
> | File | Lines and branches | Toggles |
> |---|---|---|
> | `pex_fifo.v` | 100 % | 99 % |
> | `pex_clkdiv.v`, `pex_imem.v`, `pex_reset_sync.v`, top level | 100 % | 46–100 % |
> | `pex_host_spi.v` | 95 % | 93 % |
> | `pex_csr.v` | 78 % | 40 % |
> | `pex_engine.v` | 77 % | 69 % |
> | `pex_pins.v` | 72 % | 55 % |
> | `pex_crc.v` | 71 % | 42 % |
> | **All** | **78.9 %** (748 / 948) | **58.3 %** (10,539 / 18,092) |
>
> Low toggle numbers are expected in registers whose high bits are rarely used (a 16-bit divider
> set to 4 never toggles its top bits). The long lockstep volume runs (45 million instructions)
> are not part of this measurement, so the real figure for the engine is higher.

## Functional coverage

Code coverage measures the *design's code*. **Functional coverage** measures the *spec's
features*: the verification engineer lists the things that must be seen ("a FIFO push while
full", "every opcode with every delay value", "a UART frame at each supported divider") as
**cover points**, and the testbench counts how often each happened. Combinations are **crosses**
("every opcode × blocked/not blocked"). In industry flows (SystemVerilog/UVM) functional coverage
is often the main closure metric.

> **In PEX** PEX has no separate functional-coverage model; the closest things are the formal
> `cover` statements (chapter 13) and the golden model's directed tests, one or more per spec rule
> (`sw/tests`). Adding cover points to the lockstep bench is a natural next step.

## What coverage cannot tell you

100 % coverage does not mean the design is correct:

- a line can be **executed without being checked**: if no assertion looks at its result, a wrong
  value goes unnoticed;
- coverage says nothing about **missing code**: a feature that was never implemented has no lines
  to miss;
- it says nothing about **combinations** and orders of events.

The question "would the tests notice if this were wrong?" needs a different tool.

## Mutation testing

**Mutation testing** answers exactly that question by brute force:

1. Make a **mutant**: a copy of the design with one small, deliberate bug, for example `==` changed
   to `!=`, `+ 1` to `- 1`, `1'b0` to `1'b1`, `&&` to `||`.
2. Run the test suite on the mutant.
3. If some test fails, the mutant is **killed**: the tests can see that bug. If every test passes, it
   **survived**: either the tests have a blind spot there, or the change does not actually alter
   behaviour.

The **kill rate** (killed ÷ valid mutants) measures the tests' bug-finding power.

| Outcome | Meaning | Action |
|---|---|---|
| **Killed** | A test failed | None: the tests guard this code |
| **Survived** | All tests passed | Inspect: write a test, or classify as equivalent |
| **Stillborn** | The mutant does not even compile or lint | Not counted |
| **Timeout** | The mutant hangs the simulation | Usually counted as killed (behaviour changed); PEX caps each at 10 minutes |
| **Equivalent** | The mutation changes nothing observable (e.g. `n >= 16` → `n > 16` when n can never exceed 16) | Not a test gap; excluded after inspection |

Mutation testing is expensive (a full regression per mutant), so it samples: a random subset of all
possible mutants, with a fixed seed so the run is reproducible.

> **Note** The same idea checks formal proofs (chapter 13): plant a bug, and the proof must fail.

### Running it safely

Each mutant must be built from exactly the same source as the others, and the real source tree
must never be modified.

> **In PEX** `test/mutation/mutate.py` lists 496 candidate mutations across the RTL, picks 40 with
> seed 1, and builds each in its own **git worktree** pinned to one commit (chapter 16), so neither
> the working tree nor later commits can affect the run. A **control** run with no mutation must pass
> first, or every mutant would look killed. Mutants that fail Verilator lint are stillborn. Each
> mutant then runs the chip tests and the lockstep regressions, in its own process group so a hung
> simulation can be killed at the 10-minute cap.

### PEX's result

> **In PEX** The first full run (seed 1, commit `0dfbe5e`, `test/mutation/results_1.md`) sampled
> 40 of 496 candidate mutations: 3 stillborn, 37 live, **21 killed (57 %)**. The 16 survivors,
> inspected one by one:
>
> | Survivors | Group | Example |
> |---|---|---|
> | 3 | **Not in the tested build.** The run uses the default build (CRC in both engines, no codec), so code for the codec and for engines without CRC is not compiled | `if (!HAS_CRC) illegal = 1'b0` |
> | 2 | **Equivalent** | `n >= 16` → `n > 16` where n never exceeds 16; a loop bound of 24 → 25 that only touches a nonexistent bit |
> | 1 | **Covered by formal, not by simulation** | Register-write auto-increment disabled: no simulation test writes two registers in one frame, but F-SPI-1 proves the address sequence |
> | 10 | **Real gaps in the simulation checks** | Single-step bookkeeping (2), the timer's `running` bit after expiry, `irq clear` from an instruction, the PUSH-if-full threshold, the host error bit (2), a SET encoding that should trap, the CRC-16/USB final XOR, CRC fed on every instruction |
>
> Without the 5 mutants that cannot fail (not built, or equivalent), the tests kill 21 of 32
> (66 %). The ten real gaps share a pattern: each is a feature the chip tests use only in its
> common form (debug, error reporting, the timer flag, CRC presets other than the one a test
> needs) and that the lockstep *regressions*, a handful of fixed seeds, do not reach. They are the
> next tests to write; the mutation run then gets repeated to confirm each is killed.
>
> **The rerun** (same 40 mutants, commit `e111dff`, after those tests were written): **28 of 37
> killed**. The 9 survivors were read again: 5 equivalent, 3 not built in the tested build, 1
> covered by formal F-SPI-1 only. 28 of the 29 that can fail are killed. Three survivors once
> counted as gaps turned out equivalent on a closer look (a CRC feed of zero bits, an error
> bit that a CS fall always clears first, and a single-step bit read only while stepping): reading every survivor by
> hand is part of the method.

## Using both measures

| Measure | Answers | Cost |
|---|---|---|
| Code coverage | Did the tests reach this code? | Low |
| Functional coverage | Did the tests create this situation from the spec? | Writing the cover model |
| Mutation testing | Would the tests notice a bug here? | High: one regression per mutant |
| Formal | Is this property true for every input? | Writing properties and invariants |

Coverage finds code that no test reaches; mutation finds code that tests reach but do not check.
Both turn a vague "we tested a lot" into a list of specific gaps.

## Summary

- Code coverage counts lines, branches and toggles exercised; it finds untested areas, not
  unchecked results.
- Functional coverage lists the spec's situations and counts them.
- Mutation testing plants small bugs; the kill rate measures how many the tests catch, and each
  survivor is a gap or an equivalent mutant.
- PEX: 78.9 % line/branch and 58.3 % toggle coverage; 21 of 37 mutants killed at first, ten
  specific gaps in debug, timer, IRQ-clear, error-bit and CRC-preset checks; after tests for
  them, 28 of 37 (28 of the 29 that can fail).

Next: [Formal verification](13_formal.md).
