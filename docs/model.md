# The golden model (pexsim) and assembler

The [transaction compiler](partition.md) adds a FIFO event model above the assembler. It checks fixed frames before pin simulation. The functional check still runs the actual assembled programs.

| Path | What |
|---|---|
| `sw/pexsim/` | Cycle-accurate model of the whole chip in plain Python (standard library only) |
| `sw/pexasm/` | Two-pass assembler with a static timing checker |
| `sw/firmware/` | The protocol programs (see the table in `sw/README.md`): `.pex` source, `.hex`, `_config.py` |
| `sw/tests/` | 620 pytest tests for the model, the assembler, firmware and playground checks |
| `sw/bench/` | USB low-speed reference host and model cable shared with the playground |
| `docs/spec_questions.md` | 39 places where the spec left a choice, with the reading taken |

Full API, syntax and directive reference: [`sw/README.md`](../sw/README.md). This page covers
why they exist and how to trust them.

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
../pex/bin/python -m pytest -q tests          # 620 passed
../pex/bin/python -m pexasm firmware/uart_tx.pex -o /tmp/uart_tx.hex --timing --fclk 48e6
```

The second command prints each instruction's ticks and every checked path. Change a delay
in a copy of `uart_tx.pex` by one and watch the checker reject it.

From the repository root, run `sh playground/build.sh && python3 -m http.server -d playground/_site 8000`,
then open http://localhost:8000 (or run `python3 playground/driver.py` for a text check of
all 14 scenarios). The Pages build checks these runs and both sides of the USB timing
boundary before publishing. For the 50 MHz bridge, 48 MHz USB model and 27 ns reference measurements, see [USB and the bridge](tests.md#uart-to-spi-bridge-and-usb-deadline)
and [PS/2 recovery and UART edges](tests.md#ps2-recovery-and-uart-edge-attribution).

The three [browser exhibits](../README.md#explore-pex) also use this model. To reproduce their saved captures, run these commands from the repository root after activating the Python environment.

```sh
python signal-detective/export_captures.py
python after-the-freeze/export_timing.py
python two-engines-one-bridge/export_bridge.py
python tapeout-assets/build_offline.py
```
