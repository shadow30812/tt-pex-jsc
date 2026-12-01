# Simulators and cocotb
<!-- summary: How an HDL simulator works (events, delta cycles, 4-state logic and X), event-driven versus compiled simulators (Icarus and Verilator), waveforms, and cocotb: writing testbenches in Python with coroutines, triggers and bus models, on RTL and on the gate-level netlist; and the golden model running in a browser (Pyodide, the PEX playground). -->

Chapter 10 described what a testbench does. This chapter is about the machinery that runs it:
the simulator, and **cocotb**, the Python framework PEX's testbenches are written in.

## What a simulator does

Hardware is parallel: every gate and flop works at the same time. A simulator runs on a
sequential computer, so it fakes parallelism with an **event queue**:

1. Something changes (the clock rises, an input is driven). That is an **event** at a time *t*.
2. Every process sensitive to it (an `always` block, an `assign`) is scheduled to run.
3. Running them changes more signals, which schedules more processes, still at time *t*.
4. When nothing more changes at *t*, time advances to the next scheduled event.

The rounds of step 3 at the same simulated time are **delta cycles**. They are why
non-blocking assignment (`<=`) exists: all flops read their inputs in one delta and update in a
later one, so the order in which the simulator happens to run `always` blocks does not matter.

> **Pitfall** Using blocking assignment (`=`) in clocked blocks makes the result depend on
> process order, which differs between simulators. The same RTL can then pass in one simulator
> and fail in another, or in silicon. Clocked logic uses `<=`, combinational logic uses `=`.

## Four-state logic and X

Verilog signals have four values, not two:

| Value | Meaning |
|---|---|
| `0`, `1` | Logic levels |
| `X` | Unknown: uninitialised flop, two drivers fighting, result of an X input |
| `Z` | High impedance: nobody drives the wire (chapter 2's tri-state) |

**X** is the simulator's way of saying "this could be either". A flop with no reset starts at X;
an X on the select of a mux makes the output X if the inputs differ. X **propagates**, so an
uninitialised value spreading to an output shows up as a visible failure in simulation, which is
exactly what you want, since in silicon it would be a random 0 or 1.

X is also treacherous, because Verilog's `if` treats X as false:

```verilog
if (sel) y = a; else y = b;      // sel = X picks b: RTL looks fine, silicon may pick a
```

This **X-optimism** can hide reset bugs in RTL simulation. Gate-level simulation (chapter 7) is
more pessimistic and catches some of them; 2-state simulators (below) cannot see X at all.

> **In PEX** IMEM words never written by the host are X in simulation and random in silicon,
> which lockstep exposed as a spec gap (`docs/verification.md`, item 3). The spec now says the
> host must load every word the PC can reach. Gate-level simulation starts every flop at X, so a
> flop missing its reset fails `test_reset` there (`guide/05_verification.md`).

## Event-driven and compiled simulators

| | Icarus Verilog | Verilator |
|---|---|---|
| Kind | Event-driven interpreter | Compiles Verilog to C++, cycle-based |
| Values | 4-state (X, Z) | 2-state (X becomes 0 or random) |
| Speed | Slow | 10 to 100 times faster |
| `#` delays, timing | Supported | Limited |
| Coverage | No | Line, toggle, branch |
| Lint | Basic | Thorough (chapter 3) |

Using **two simulators** is itself a check: RTL that depends on scheduling order or on X
behaviour often gives different results in each.

> **In PEX** Icarus is the default (`SIM ?= icarus` in `test/Makefile`), matching Tiny Tapeout's
> flow. The chip tests and lockstep also pass under Verilator, which measures coverage
> (chapter 12).

## Waveforms

Simulators can dump every signal change to a file and a viewer draws it as waveforms, the main
debugging tool when a test fails. Common formats are **VCD** (text, large) and **FST** (compressed).
**GTKWave** and **Surfer** are open-source viewers.

> **In PEX** `test/tb.v` dumps `tb.fst`; `test/tb.gtkw` is a saved GTKWave layout with the
> interesting signals.

## cocotb: testbenches in Python

Traditional testbenches are written in Verilog or SystemVerilog (often with the **UVM** library
in industry). **cocotb** (coroutine co-simulation testbench) lets you write them in **Python**
instead, while the simulator runs the Verilog DUT. Python brings its libraries (random numbers,
data structures, the golden model itself) into the testbench.

How it fits together:

- a thin Verilog **top** (`tb.v`) instantiates the DUT and declares the wires the test drives;
- the simulator loads cocotb through its VPI/VHPI interface;
- Python code reads and writes signals by name (`dut.rst_n.value = 0`) and **waits** on
  simulator events.

### Coroutines and triggers

A cocotb test is an `async` Python function. It runs until it `await`s a **trigger**, at which
point the simulator advances until that trigger fires:

| Trigger | Waits until |
|---|---|
| `RisingEdge(dut.clk)`, `FallingEdge(...)` | The signal's next edge |
| `ClockCycles(dut.clk, n)` | n rising edges |
| `Timer(80, "ns")` | Simulated time passes |
| `ReadOnly()` | The end of the current time step, when all signals have settled |
| `with_timeout(coro, 50, "us")` | A coroutine finishes, or fail |

Several coroutines run concurrently with `cocotb.start_soon(...)`, which is how a clock
generator, a bus model and the main test run "at the same time".

From `test/test.py`, PEX's first chip test:

```python
@cocotb.test()
async def test_project(dut):
    await reset(dut)                                   # clock, rst_n low, then high
    pex = Pex(dut)                                     # host driver over the SPI pins

    assert await pex.read(0x00) == 0x5045, "ID register"
    assert int(dut.uio_oe.value) == 0, "no pad driven before PIN_OWNER is written"

    await pex.load(0, UART_TX)                         # program words over SPI
    await pex.configure(0, uart_cfg(BAUD))
    await pex.enable(0b0001)
    await pex.run(0)
    await pex.set_owner(TX_PIN, 2)                     # G13 owned by engine 0

    sink = UartSink(dut.g13, baud=BAUD, bits=8)        # third-party UART receiver
    msg = b"PEX!\x00\xff\x55"
    await pex.send(0, msg)
    ...
    assert bytes(got) == msg
```

Everything a host would do happens through the real SPI pins, and the answer comes from a UART
model PEX did not write.

### Bus models

**cocotb extensions** provide BFMs for common buses: `cocotbext-uart` (`UartSource`,
`UartSink`), `cocotbext-spi`, `cocotbext-i2c`. They turn pin-level traffic into bytes and back.

> **In PEX** `test/spi_host.py` is PEX's own SPI master for the host link (mode 0, CS setup and
> hold, a configurable half period); `test/pexhost.py` builds the host driver on top of it.
> Protocol pins are checked with the third-party models. For open-drain I2C, `tb.v` models
> the bus as the AND of every driver, as a pull-up resistor would (chapter 14).

### Running the tests

cocotb uses a Makefile: `make` builds the simulation and runs every test; variables select
the simulator and tests. Results are written to `results.xml` in JUnit format, which CI reads
(chapter 16).

> **In PEX**
>
> ```bash
> make -C test                                 # all chip tests, flip-flop build, Icarus
> make -C test SRAM=yes CODEC1=yes             # the submitted build
> make -C test COCOTB_TEST_MODULES=test_reset  # one module
> make -C test GATES=yes                       # gate level, on gate_level_netlist.v
> ```

> **Pitfall** cocotb 2.x writes `failures="0"` into `results.xml` even when everything passes.
> A CI step that searched for the word "failure" therefore failed every run. PEX's workflow now
> checks for `<failure` or `<error` elements instead.

## Gate-level simulation with cocotb

The same test runs on the hardened netlist: the Makefile swaps the RTL sources for
`gate_level_netlist.v` plus the PDK's cell models, and defines `GL_TEST`, `FUNCTIONAL` (zero
delay) and `SIM`. Because `tb.v` only touches the top-level ports, nothing in the test changes.
Tests that read internal signals (like lockstep) cannot run at gate level, since synthesis
renames or removes internal signals.

## A model in the browser

A *golden model* (chapter 10) is usually a program on the engineer's own machine. PEX's model,
`pexsim`, and assembler, `pexasm`, are plain Python with no packages beyond the standard
library, so they also run in a web browser through **Pyodide**: the CPython interpreter
compiled to **WebAssembly**, a portable instruction format every modern browser can execute
at close to native speed. The page downloads the interpreter once (a few megabytes), then the
model's source files, and calls them like any Python module. Nothing runs on a server: the
page is static files, which is why GitHub Pages can host it.

The PEX playground (`playground/`, served at the repository's GitHub Pages address under
`/playground/`) does what the tests do. It assembles the firmware text from an editor box,
sets up the pins and a bus model taken from a test in `sw/tests` (a UART decoder, an I2C
target that ACKs, MOSI looped back to MISO, a WS2812 pulse decoder, pin changes for the logic analyzer), steps the chip cycle by
cycle and draws every pad as a waveform. An edit to the firmware shows up on the pins: change
the bit count of the UART loop and the decoder reports wrong bytes. A thousand cycles take
under a tenth of a second, fast enough to experiment by trial.

What it is not: the RTL. The playground runs the model, which agrees with the RTL every cycle
in the lockstep regressions (chapter 10), so its waveforms are what the chip would do, but it
cannot show a bug the model shares with the hardware.

## Summary

- A simulator advances an event queue; delta cycles and non-blocking assignment make
  parallel flops order-independent.
- Verilog is 4-state; X shows unknowns but `if` is X-optimistic.
- Icarus (event-driven, 4-state) and Verilator (compiled, fast, 2-state, coverage) complement
  each other.
- cocotb writes testbenches as Python coroutines that await simulator triggers, with BFMs for
  common protocols; the same test runs on RTL and on the gate-level netlist.
- A pure-Python model runs unchanged in a browser through Pyodide (Python on WebAssembly):
  the PEX playground assembles firmware and draws the pins with no server.

Next: [Coverage and mutation testing](12_coverage.md).
