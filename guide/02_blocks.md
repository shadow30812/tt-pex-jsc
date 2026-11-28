# 02 Infrastructure blocks

These are the blocks around the engines: everything a byte passes through between the host
and a pin, apart from the engine itself. They are small, so each one is tested on its own
first (level L1 of the verification plan).

| File | Block | Spec |
|---|---|---|
| `src/pex_reset_sync.v` | Reset synchronizer | plan 11.4 |
| `src/pex_fifo.v` | TX/RX FIFO | isa.md 5.5–5.7 |
| `src/pex_clkdiv.v` | Fractional clock-enable divider | isa.md 3 |
| `src/pex_pins.v` | Pin subsystem | isa.md 10 |
| `src/pex_host_spi.v` | Host SPI bridge | regs.yaml `host_spi` |
| `src/pex_csr.v` | Register block (generated) | regs.yaml |

---

## Theory

### Reset: assert asynchronously, release synchronously

A flip-flop's reset input has timing rules like its data input. *Recovery* and *removal*
times say how far from a clock edge the reset may be released. If `rst_n` rises right at a
clock edge, some flops may leave reset this cycle and others the next, and the design starts
in a state that never exists in simulation.

The standard fix is a two-flop reset synchronizer. `rst_n` falling clears both flops at once
(asynchronously, so reset works even without a clock), but the release is clocked through two
flops, so it always happens a fixed distance after a clock edge. Everything else then uses a
plain synchronous reset on the synchronizer's output. On Tiny Tapeout the clock runs during
reset, so synchronous reset is safe.

Silicon flops do not power up at 0. Anything the design relies on must be set by reset. The
datapath (FIFO storage, for example) does not need it, because control state stops it being
read before it has been written.

### FIFOs: first-word fall-through and the extra pointer bit

A FIFO is a small circular buffer with a write pointer and a read pointer. With `DEPTH`
entries, the pointers are `log2(DEPTH)` bits plus **one extra bit**. The low bits index the
memory; the extra bit records how many times the pointer has wrapped. Then:

- empty: the pointers are equal,
- full: the low bits are equal and the extra bits differ (the writer is exactly one lap ahead),
- level: `wp - rp` in modular arithmetic.

This avoids a separate occupancy counter. The PEX FIFO is *first-word fall-through* (FWFT):
`dout` always shows the oldest word, and `pop` just advances. An engine can then test "is
there data?" and use the data in the same cycle, which its single-tick instructions need.

### Fractional clock dividers, and why they are enables

A protocol bit time is rarely a whole number of clock cycles: 115200 baud at 50 MHz is
434.03 cycles per bit. With 4 ticks per bit, each tick should be 108.5 cycles. A fractional
divider gets this by alternating between 108 and 109 cycles so the *average* is right. An
8-bit accumulator adds `FRAC` every tick, and its carry stretches the next interval by one
cycle. This is the same scheme as a Bresenham line or RP2040 PIO's 16.8 divider. The
instantaneous error is at most one cycle (20 ns), far inside any UART's tolerance.

The divider outputs a one-cycle **tick enable**, not a new clock. Every flop stays on the
single clock `clk` and only updates when its enable is high. Derived clocks would make a
second clock domain, which means clock-tree work, extra timing analysis and CDC proofs.
Enables give the same behaviour for free.

### Synchronizers, metastability and fixed latency

An input pad can change at any moment. If it changes inside a flop's setup/hold window, the
flop can go *metastable*: its output sits between 0 and 1 for an unbounded (but
exponentially unlikely) time. Feeding that into logic can make different flops read it
differently. The standard defence is two flops in series. The first may go metastable, but
it has a full clock period to resolve before the second samples it. The mean time between
failures grows exponentially with that resolution time, and at 50 MHz two flops are plenty.

PEX relies on a consequence of this: every input is seen **exactly 2 cycles late**, always.
Because the latency is fixed and known, the assembler can compute when a program samples a
pin relative to the edge it is meant to catch (isa.md 7.6). A design with a variable input
delay could not promise cycle-exact timing.

### Glitch filters

Some buses specify spike suppression. I2C fast mode requires ignoring pulses shorter than
50 ns, which is under 3 cycles at 50 MHz. The filter only lets the engine see a new value
after the synchronized input has differed from the current filtered value for L cycles in a
row (L = 2, 3 or 7). A glitch shorter than L never gets through; a real edge gets through
L cycles late.

### Open drain and pin ownership

I2C, 1-Wire and PS/2 lines are *open drain*. Every device can pull the line low but never
drives it high; a resistor pulls it high when nobody pulls low. That makes the line a wired
AND: any device can hold it low (that is how I2C clock stretching and arbitration work), and
two devices can never short a driven 1 against a driven 0.

On Tiny Tapeout only the 8 `uio` pins have an output enable (`uio_oe`), so only they can
release a line. PEX implements open drain on them as: output value always 0, output enable =
NOT(value). Writing 1 releases the line, writing 0 pulls it low. A second rule makes driver
conflicts impossible by construction: each pin has exactly one *owner* (an engine, the host's
static GPIO registers, or nobody), chosen by the host in `PIN_OWNER`. Engines compute what
they would like to drive on every pin, but only the owner's wish reaches the pad.

### SPI mode 0, and oversampling it

SPI has a clock (SCK), chip select (CS_N, active low) and one data line each way (MOSI,
MISO). Mode 0 (CPOL = 0, CPHA = 0) means SCK idles low, and both sides sample data on the
rising edge and change it on the falling edge.

The host bridge does not clock anything from SCK. It treats SCK, CS_N and MOSI as ordinary
asynchronous inputs: it synchronizes them (2 flops) and detects edges by comparing with the
previous value. That keeps the whole chip in one clock domain, at the price of speed. A
rising edge is noticed about 3 cycles after it happens; MISO is then updated and has to be
stable at the host's next rising edge. Working through the delays (sync, edge detect, output
register, pad) gives a safe limit of **SCK ≤ fclk/8** (6.25 MHz at 50 MHz; isa.md D14). The
bench checks this limit and slower odd ratios.

A frame is CS_N low, a command byte, a payload, CS_N high. A data word only takes effect
when its 16th bit arrives, so a host that aborts a frame mid-word (CS_N rises early) can
never cause a half-written register.

### One source of truth for registers

The register map is needed in four places: the RTL, the golden model, the host driver and
the documentation. If they are written separately they drift apart. `sw/regs/gen.py` reads
`docs/regs.yaml` and generates `src/pex_csr.v`, `sw/regs/pex_regs.py` and `docs/regs.md`. CI
fails if a generated file is out of date (`gen.py --check`). Registers whose state lives
elsewhere (engine PC, FIFOs, flags) are *external*: the generated block only decodes their
address and gives the owning module read data in and write/read strobes out.

---

## Design choices

| Choice | Alternatives | Why this one | Cost |
|---|---|---|---|
| Synchronous reset everywhere except the synchronizer | Async reset on every flop | Simpler timing (no recovery/removal checks on thousands of flops), easy to model in Python | Reset needs the clock running (true on Tiny Tapeout) |
| FWFT FIFO with an extra pointer bit | Standard (registered-read) FIFO; occupancy counter | Engines test and consume in one tick; no counter | Read data is a mux after the memory (small at depth 4) |
| Divider = enable generator | Derived clocks | One clock domain, no CDC | None measurable |
| Divider holds its phase while the engine is disabled | Clear on disable | Matches isa.md 3 literally; the host aligns engines with `div_restart` | Host must use `div_restart` to align |
| Owner per pin, chosen by the host | Priority merge of engine outputs (PIO) | Two drivers on one pad are impossible by construction (formal property F-PIN-1) | 3 bits per pin of configuration |
| Virtual and output pins read back their own output register | Read 0 | Engines can read each other's virtual pins with the same 2-cycle latency as real pins | None |
| SPI oversampled in the core clock | SPI in its own SCK domain with CDC | No CDC to verify | SCK ≤ fclk/8 (still ~0.7 MB/s) |
| Registers generated from YAML | Hand-written | RTL, model, driver and docs can't disagree | One generator script to maintain |

---

## Tests

All benches live in `test/unit/` and run from `test_units.py` with cocotb's Python runner.
Each one drives random stimulus and compares the RTL **every cycle** with a small Python
reference written from the spec.

| Bench | Reference | What it checks |
|---|---|---|
| `unit_fifo` (depth 2, 4, 8) | `collections.deque` | level, full, empty, dout each cycle; push-when-full and pop-when-empty refused; flush; coverage of full, empty and push+pop when full |
| `unit_clkdiv` | isa.md 3 algorithm | tick pattern for 27 INT/FRAC settings with random enable gaps and restarts; spacing is always INT or INT+1, exactly INT when FRAC = 0 |
| `unit_pins` | isa.md 10 in Python | every output and every synchronized/filtered input each cycle for 6000 cycles of random owners, inversion, open drain, filters, loopback, GPIO and glitchy inputs |
| `unit_host_spi` | register file and real FIFOs in `tb_host_spi.v` | status byte, write/read bursts and address wrap, aborted frame, program load accepted and refused, bad engine number, TX FIFO overflow, RX level and underflow, bad command, SCK from fclk/8 to fclk/33 with random phase |
| `unit_csr` | `sw/regs/pex_regs.py` | reset values, stored bit masks, read mux, external read/write strobes, w1s pulses, for 3000 random accesses |

### Bug found

The pin bench found that if the host shortened a pin's filter length (say 7 → 2) while that
pin's counter had already passed the new length, the counter never equalled the new length
again, and the pin could stay stuck on its old value until the counter wrapped round. The
compare is now "count + 1 ≥ L" in both the RTL and the reference.

### Reproduce

```bash
. ./env.sh
/usr/bin/python3 sw/regs/gen.py --check            # generated files up to date (system Python has PyYAML)
for f in src/*.v; do verilator --lint-only -Wall -Wno-PINCONNECTEMPTY -Isrc $f --top-module $(basename $f .v); done
yosys -q -p "read_verilog -sv src/pex_*.v; hierarchy -check"
cd test/unit && python -m pytest -q                # 7 passed, about 10 s
SEED=3 python -m pytest -q -k host_spi             # one block with a fixed seed
```

Each bench prints its seed (`SEED=...` in the log), so any failure can be replayed exactly.

## Next

Phase 2: the engine (`pex_engine.v`, `pex_crc.v`), the IRQ flags and barrier, and the top
level that wires everything to the Tiny Tapeout pins. See [03 Engine](03_engine.md) once
written.
