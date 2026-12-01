# Verification fundamentals
<!-- summary: What verification is and why it dominates chip projects: testbenches, the DUT, self-checking tests, directed and constrained-random stimulus, reference models, scoreboards, bus functional models, lockstep comparison, verification levels, and the independence that makes an answer key trustworthy. -->

**Verification** answers one question: *does the design do what the specification says?* On an
ASIC a bug found after tape-out costs a new chip, so industry teams typically spend more effort
verifying a design than writing it. The competition PEX was built for says so directly: as AI
writes more hardware, verification becomes the important part.

Chapters 4 to 7 checked that the layout matches the netlist and meets timing. This chapter and
the next three check that the *design itself* is right.

## Words you will meet

| Term | Meaning |
|---|---|
| **DUT** (design under test) | The RTL being verified; for PEX's chip tests, `tt_um_shadow30812_pex` |
| **Testbench** | Everything around the DUT that drives its inputs and checks its outputs. Not synthesised |
| **Stimulus** | The input values the testbench applies |
| **Checker** | Code that decides whether an output is right |
| **Reference model** / **golden model** | An independent implementation that computes the expected result |
| **Scoreboard** | A store of expected results that the checker compares actual results against, in order |
| **BFM** (bus functional model) | Testbench code that speaks a protocol (drives a UART line, acts as an I2C target) so tests work at the level of bytes, not pin wiggles |
| **Regression** | The whole set of tests, re-run after every change |
| **Spec** | The written description of correct behaviour; the source of truth |

## Self-checking tests

The oldest way to test RTL is to simulate it and look at the waveforms. That does not scale:
nobody re-inspects a thousand waveforms after every change. A **self-checking** test computes
its own verdict:

```python
await uart.write(b"\x5A")              # stimulus through a BFM
got = await host.read_rx_fifo()       # actual result
assert got == [0x5A], got             # checker: pass or fail, no human needed
```

Then the regression can run on every push (chapter 16), and a failure names itself.

## Where do expected values come from?

Every check compares the DUT with an **answer key**. The quality of verification is the quality
of that key.

| Source of expected values | Strength | Weakness |
|---|---|---|
| Written by hand in the test (`assert got == 0x5A`) | Simple, clear | Only covers cases someone thought of; the author may share the RTL's misunderstanding |
| A reference model | Covers any stimulus, including random | Only as independent as its author |
| A third-party model or standard | Truly independent | Not always available |
| Mathematical properties (chapter 13) | Holds for all inputs | Only for what you can state as a property |

### The independence problem

If the same person (or AI session) writes the RTL and the expected values, both can carry the
same wrong belief about the spec, and every test passes. The test then confirms the
misunderstanding instead of catching it. **Independence** of the answer key is what turns
"the tests pass" into evidence.

> **In PEX** Four answer keys, none derived from the RTL (`docs/verification.md`): the spec
> itself (`docs/isa.md`, `docs/regs.yaml`); the golden model `sw/pexsim`, written by a separate
> session that never saw `src/`; third-party BFMs (`cocotbext-uart`, `cocotbext-spi`,
> `cocotbext-i2c`); and reference models written from protocol standards (USB 2.0, NEC, the
> WS2812 datasheet). When RTL and model disagreed, neither was assumed right: the spec decided,
> and if the spec was silent, a rule was written into it first. That process found 5 RTL bugs
> and 5 spec gaps.

## Directed and random stimulus

**Directed tests** apply hand-chosen inputs for a specific feature or corner case: "a FIFO push
in the same cycle as a pop when full". They are readable and targeted, but only find bugs
someone imagined.

**Random tests** generate inputs from a random number generator. They find the bugs nobody
imagined, because they try combinations no one would write by hand. Pure random input is mostly
garbage, though, so in practice tests are **constrained random**: random within rules that keep
the stimulus legal and interesting (only valid instructions, realistic FIFO traffic, pins that
toggle).

Two rules make random testing useful:

- **Seeds**: the generator is seeded, and the seed is printed. A failing seed reproduces the
  failure exactly and becomes a regression test.
- **A checker that needs no hand-written answers**: random stimulus requires a reference model,
  because nobody can write the expected result for a random program.

> **In PEX** `test/lockstep/progs.py` generates constrained-random programs: only legal
> encodings, blocking instructions allowed, configurations and pin owners random, host
> traffic random. A deadlock is not a failure as long as RTL and model agree on it.

## Lockstep comparison

The strongest form of model-based checking runs the DUT and the model **side by side from reset
and compares them every cycle**. This is **lockstep** (or co-simulation). A difference is
caught in the cycle it appears, not thousands of cycles later when it finally reaches an output,
which makes debugging far easier.

<figure>
<svg viewBox="0 0 560 170" width="560" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="1.5">
<rect x="20" y="60" width="110" height="50" rx="5"/><text x="34" y="82" fill="currentColor" stroke="none" font-size="12">random program</text><text x="40" y="98" fill="currentColor" stroke="none" font-size="12">+ host traffic</text>
<rect x="200" y="20" width="140" height="45" rx="5"/><text x="222" y="47" fill="currentColor" stroke="none" font-size="12">RTL (simulator)</text>
<rect x="200" y="105" width="140" height="45" rx="5"/><text x="212" y="132" fill="currentColor" stroke="none" font-size="12">golden model (pexsim)</text>
<rect x="410" y="60" width="120" height="50" rx="5"/><text x="424" y="82" fill="currentColor" stroke="none" font-size="12">compare every</text><text x="440" y="98" fill="currentColor" stroke="none" font-size="12">cycle</text>
<path d="M130 85 L200 42 M130 85 L200 127 M340 42 L410 80 M340 127 L410 92"/>
</svg>
<figcaption>Lockstep: the same stimulus drives the RTL and the model; their pads and architectural state are compared continuously.</figcaption>
</figure>

> **In PEX** `test/lockstep/lockstep.py` drives the RTL through its real SPI bridge, watches the
> bridge's internal strobes and replays each host access into the model on the cycle it takes
> effect. Every cycle it compares the pads; after every retired instruction it compares PC, X,
> Y, ISR, OSR, their counts and FLAG; with the codec it compares 27 codec state variables every
> cycle. Over 8687 seeds it checked 45.2 million retired instructions. Because it reads internal
> signals, it runs on RTL only, never at gate level.

## Verification levels

Testing everything only at the top level is slow and makes failures hard to localise. Projects
verify at several levels, each catching different bugs:

| Level | What is under test | Good at |
|---|---|---|
| **Unit / block** | One module (a FIFO, the divider) | Exhaustive corner cases, fast |
| **Model** | The reference model itself, against the spec | Making the answer key trustworthy |
| **Subsystem / integration** | Several blocks together | Interface misunderstandings |
| **System / chip** | The whole chip through its real pins | End-to-end behaviour, real use cases |
| **Gate level** | The synthesised netlist | Synthesis and reset problems (chapter 7) |
| **Formal** | A block, against properties | Proof for all inputs (chapter 13) |

> **In PEX** L1 blocks (`test/unit`), L2 model (`sw/tests`, 391 tests), L3 lockstep
> (`test/lockstep`), L4 protocols (`test/test.py`, `test_pairs.py`, `test_reset.py`: 14 chip
> tests on four builds), L5 gate level (`gl_test`), and formal (`formal/`, 17 properties). The
> table with results is in `docs/verification.md`.

## Testing the protocols

A protocol test loads real firmware into the chip over the real host interface and talks to a
BFM on the pins. The chip is tested the way it will be used.

> **In PEX** `test_uart_rx` loads `uart_rx.pex`, has `cocotbext-uart` send bytes, and checks the
> bytes arrive in the RX FIFO. `test_pairs.py` runs two protocols at once with random host
> traffic; `test_reset.py` resets the chip in the middle of a transfer, reloads and checks that
> no pad was driven before the host reassigned it.

## When tests and design disagree

A failing test means *something* is wrong, not that the RTL is. The bug can be in the RTL, the
model, the testbench, or the spec. The discipline:

1. Reproduce with a fixed seed.
2. Find the first cycle of disagreement.
3. Read the spec. Whatever it says is right. If it says nothing, decide, write the decision into
   the spec, then fix the side that disagrees.
4. Add a regression test that fails on the old code.

> **Pitfall** A test that was "fixed" by changing the expected value to match the RTL has stopped
> testing anything. PEX recorded a real case: a formal property for the host bridge had been
> written to match the RTL and passed while the RTL had a bug (bug 10 in
> `docs/verification.md`). Rewritten from the spec, it failed on the old RTL.

## How do you know you are done?

You never prove there are no bugs by testing; you gather evidence. Two measures of that
evidence are the subject of chapter 12:

- **coverage**: how much of the design the tests exercised;
- **mutation testing**: whether the tests notice when the design is deliberately broken.

## Summary

- Verification checks the design against the spec; on an ASIC it is most of the work.
- Tests must be self-checking, and their answer keys independent of the RTL.
- Directed tests target known corners; constrained-random tests with a reference model find
  the unknown ones; seeds make failures reproducible.
- Lockstep compares RTL and model every cycle and catches a difference at its source.
- Verify at several levels, from blocks to gate level; formal proofs complement simulation.

Next: [Simulators and cocotb](11_simulation.md).
