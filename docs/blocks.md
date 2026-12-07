# Infrastructure blocks

These are the blocks around the engines: everything a byte passes through between the host
and a pin, apart from the engine itself. They are small, so each one is tested on its own
first (level L1 in [tests.md](tests.md)).

| File | Block | Spec |
|---|---|---|
| `src/pex_reset_sync.v` | Reset synchronizer | |
| `src/pex_fifo.v` | TX/RX FIFO | isa.md 5.5–5.7 |
| `src/pex_clkdiv.v` | Fractional clock-enable divider | isa.md 3 |
| `src/pex_pins.v` | Pin subsystem | isa.md 10 |
| `src/pex_host_spi.v` | Host SPI bridge | regs.yaml `host_spi` |
| `src/pex_imem.v` | Instruction memory | [SRAM and flip-flop variants](sram.md) |
| `src/pex_csr.v` | Register block (generated) | regs.yaml |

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
| `unit_imem` (32 and 64 words, FF and SRAM) | Python memory model | random reads and writes, including each implementation’s read behavior during a write |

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
python -m pytest -q test/unit                      # 11 parameterized cases
SEED=3 python -m pytest -q test/unit -k host_spi             # one block with a fixed seed
```

Each bench prints its seed (`SEED=...` in the log), so any failure can be replayed exactly.
