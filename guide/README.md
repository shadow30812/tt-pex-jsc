# PEX guide

This is the working guide for PEX, a programmable protocol-emulator chip for the Jane Street
protocol-emulator ASIC competition (Tiny Tapeout, IHP SG13CMOS5L, 8×4 tiles, deadline
January 18, 2027). It is written so that someone who has not seen the project before can:

1. learn the theory each part of the chip relies on,
2. reproduce every result in it with the exact commands given, and
3. carry on with the plan after the last finished phase.

The specification lives in `docs/` (`isa.md`, `regs.yaml`). The guide explains it; when the two
disagree, `docs/` wins.

## Pages

| Page | Covers | Status |
|---|---|---|
| [01 Setup](01_setup.md) | Tools, the Python env, the repo layout, CI | done |
| [02 Infrastructure blocks](02_blocks.md) | Reset synchronizer, FIFO, fractional divider, pin subsystem, host SPI bridge, generated registers: theory, design choices, tests | done |
| 03 Engine | The engine and its ISA, CRC unit, IRQs and barrier | next |
| 04 Golden model and assembler | pexsim, pexasm, the timing checker | in progress (separate agent) |
| 05 Verification | Directed, random lockstep, protocol models, concurrency, reset-reload | planned |
| 06 Hardening | LibreLane via CI, area, timing, gate-level test | planned |
| 07 Formal | SymbiYosys properties | planned |
| 08 SRAM | IHP SRAM macro behind the IMEM wrapper, flip-flop fallback | planned |
| 09 Adding a protocol | Handoff: datasheet to firmware to test | planned |

## Results so far

Every number here is produced by a command in the linked page.

| Result | Value | Reproduce |
|---|---|---|
| Unit tests (L1) | 7/7 groups pass (FIFO at depth 2/4/8, divider, pins, host SPI ×6 cases, CSR), seeds 1–5 and random | [02](02_blocks.md#reproduce) |
| Lint | Verilator `-Wall` clean on every `src/pex_*.v`; Yosys reads all sources | [02](02_blocks.md#reproduce) |

## Where things are

```
docs/      isa.md (ISA + timing, normative)  regs.yaml (register map, normative)  regs.md (generated)
src/       synthesizable RTL; pex_csr.v is generated, never edit it
sw/regs/   gen.py (regs.yaml -> pex_csr.v, pex_regs.py, regs.md)
sw/pexsim  golden model, sw/pexasm assembler, sw/firmware protocol programs (phase 4)
test/      test.py = template smoke test (also run at gate level); unit/ = L1 benches
guide/     this guide
env.sh     . ./env.sh  sets up PATH and the Python env
```

## How to continue

The plan is `PEX Practical Plan.html` (one folder up from the repo). Phases, in order, with the
rule that nothing in a later tier starts before the earlier one is verified and hardened:
core (2 engines, UART/SPI/I2C, tests, green GDS) → SRAM swap → stretch 1 (4 engines, SPI
peripheral and I2C target firmware) → stretch 2 (line codec, USB) as documented future work.
Each page ends with a "Next" section saying exactly what comes after it.
