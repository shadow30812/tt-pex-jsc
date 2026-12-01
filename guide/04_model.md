# 04 Golden model and assembler

| Path | What |
|---|---|
| `sw/pexsim/` | Cycle-accurate model of the whole chip in plain Python (standard library only) |
| `sw/pexasm/` | Two-pass assembler with a static timing checker |
| `sw/firmware/` | UART TX, UART RX, SPI controller (mode 0), I2C write: `.pex` source, `.hex`, `_config.py` |
| `sw/tests/` | 328 pytest tests for the model, the assembler and the firmware |
| `docs/spec_questions.md` | 38 places where the spec left a choice, with the reading taken |

Full API, syntax and directive reference: [`sw/README.md`](../sw/README.md). This page covers
why they exist and how to trust them.

---

## Theory

### What a golden model is for

A testbench needs to know the right answer. For a FIFO that is easy (a Python `deque`). For
a processor running random programs it is not: someone has to work out what every
instruction should have done. A **golden model** is a second, simple implementation of the
spec whose only job is to be obviously correct. The RTL and the model run the same program
side by side, and any difference is a bug in one of them, or a hole in the spec.

The model only helps if its mistakes are *independent* of the RTL's. If one person writes
both from the same understanding, they share the same misreadings and agree on the wrong
answer. So pexsim was written by a separate agent that saw only `docs/isa.md` and
`docs/regs.yaml`, never `src/` or the RTL tests. Every place where it had to guess is in
`docs/spec_questions.md`. Those are exactly the places to check when the RTL and the model
disagree.

### Cycle accuracy

pexsim models every clock cycle: the divider tick, synchronizer and filter delays, the
output register, FIFO levels, the CRC queue. `Chip.step(ui_in, uio_in)` is one rising edge
and returns the pads. So the model and the RTL can be compared on every pad on every cycle,
not just on final results. The price is speed (tens of thousands of cycles per second), which
is plenty for tests.

The order of events inside one model cycle is fixed and written down in `sw/README.md`
("Order of events in one cycle"). Most cycle-level disagreements come down to this order:
does a host write land before or after an engine reads the same register in that cycle?

### Static timing checking

Each instruction takes exactly 1 + D ticks unless it blocks (03). So for a protocol with a
fixed bit time the assembler can *prove* every bit takes N ticks, without running it. Mark
the points where waiting is legitimate (`.boundary`, or a blocking instruction) and set
`.period N`. The checker then walks every path between timing points, following both arms of
every conditional jump, and adds up the ticks. A path that is off by one tick, which would
be a slow drift in a UART, is a build error with the lines involved.

---

## Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Model in plain Python, stdlib only | C++ model, Verilator-compiled RTL as the model | Readable by anyone, no build, runs anywhere; easy to edit by hand when the ISA changes | ~100× slower than C++ (doesn't matter at test sizes) |
| Model written blind, from the spec | Same author as the RTL | Independent errors, so disagreements are real signals | Spec holes surface as mismatches that need a decision |
| Separate hand-written encoder in the model tests | Use pexasm in the opcode tests | Opcode tests don't depend on the assembler being right | Two encoders to keep in step (only if the ISA changes) |
| Playground: the model in the browser (Pyodide, `playground/`, published by the `pages` workflow at `/playground/`) | A hosted server running the model; a JavaScript port; recorded waveforms only | Stdlib-only Python runs unchanged in WebAssembly, so there is one model, no server and nothing to keep in sync; GitHub Pages hosts static files | First load downloads ~10 MB of Pyodide; Pages holds one site, so the `pages` workflow also rebuilds the gds viewer page after each gds run |
| Timing checker inside the assembler | Separate lint tool; simulate and measure | Errors appear at build time, with line numbers | Can't follow computed jumps (`out pc`, `mov pc`): an error when `.period` is set |

---

## Reproduce

```bash
. ./env.sh
cd sw
../pex/bin/python -m pytest -q tests          # 328 passed, about 2 s
../pex/bin/python -m pexasm firmware/uart_tx.pex -o /tmp/uart_tx.hex --timing --fclk 50e6
```

The second command prints each instruction's ticks and every checked path. Change a delay
in a copy of `uart_tx.pex` by one and watch the checker reject it.

The browser playground: `sh playground/build.sh && python3 -m http.server -d playground/_site 8000`,
then open http://localhost:8000 (or `cd playground && python3 driver.py` for a text check of
all five scenarios).

## Next

Use the model as the reference for the RTL: random lockstep ([05](05_verification.md)).
