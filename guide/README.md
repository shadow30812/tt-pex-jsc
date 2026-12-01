# PEX guide

This is the working guide for PEX, a programmable protocol-emulator chip for the Jane Street
protocol-emulator ASIC competition (Tiny Tapeout, IHP SG13CMOS5L, 8×4 tiles, deadline
January 18, 2027). It is written so that someone who has not seen the project before can:

1. learn the theory each part of the chip relies on,
2. reproduce every result in it with the exact commands given, and
3. carry on with the plan after the last finished phase.

For the background itself from zero (what synthesis, STA, DRC, LVS, coverage or k-induction
are), read the theory book first: [theory/](../theory/src/index.md), 19 chapters.

The specification lives in `docs/` (`isa.md`, `regs.yaml`). The guide explains it; when the two
disagree, `docs/` wins.

## Pages

Carrying on without help? Read [09 Handoff](09_handoff.md) first. Carrying on with another AI
assistant? Give it the prompt in [11](11_ai_assistant.md).


| Page | Covers | Status |
|---|---|---|
| [01 Setup](01_setup.md) | Tools, the Python env, the repo layout, CI | done |
| [02 Infrastructure blocks](02_blocks.md) | Reset synchronizer, FIFO, fractional divider, pin subsystem, host SPI bridge, generated registers: theory, design choices, tests | done |
| [03 Engine](03_engine.md) | The engine and its ISA, CRC unit, IRQs and barrier, top level, first UART test | done |
| [04 Golden model and assembler](04_model.md) | pexsim, pexasm, the timing checker, why the model was written blind | done |
| [05 Verification](05_verification.md) | Verification levels, random lockstep, bugs found, protocol tests | in progress |
| [06 Hardening](06_hardening.md) | LibreLane via CI, run history, area and timing, gate-level test | FF 32-word build green; **SRAM 64-word build green** (on `main`) |
| [07 Formal](07_formal.md) | BMC vs k-induction, invariants, cover and mutation checks; FIFO, pins and divider proofs | done (blocks) |
| [08 SRAM](08_sram.md) | IHP SRAM macro behind the IMEM wrapper, flip-flop fallback | Hardened and green 2026-12-01 (run 46500860635); `main` builds it |
| [10 Line codec](10_codec.md) | Stretch 2: line codes, clock recovery, bit stuffing, USB low speed on the chip; why 10BASE-T and USB full speed are out of reach; which protocols PEX can run | **On the chip**: codec in engine 1 (`PEX_CODEC1`), hardened green 2026-12-01 |
| [09 Handoff](09_handoff.md) | **Start here if carrying on alone**: current state, next steps, recipes (lockstep mismatch, adding a protocol, changing the ISA by hand, hardening failures, SRAM fallback), submission checklist | kept current after every step |
| [11 Working with another AI assistant](11_ai_assistant.md) | A prompt for an assistant that cannot see the repo (e.g. Gemini), `guide/ai_bundle.sh` to pack files for it, which files to ask for and how to get them | done |

## Results so far

Every number here is produced by a command in the linked page.

| Result | Value | Reproduce |
|---|---|---|
| Unit tests (L1) | 7/7 groups pass (FIFO at depth 2/4/8, divider, pins, host SPI ×6 cases, CSR), seeds 1–5 and random | [02](02_blocks.md#reproduce) |
| Lint | Verilator `-Wall` clean on every file in `src/` (only `PINCONNECTEMPTY` waived); Yosys synthesis with no latches | [02](02_blocks.md#reproduce) |
| Chip-level UART smoke test | `PEX!\x00\xff\x55` sent by engine 0 and decoded by `cocotbext-uart` at 1 Mbaud | [03](03_engine.md#reproduce) |
| Chip-level SPI controller | engine 1, firmware from pexasm, against `cocotbext-spi` loopback target at 3.125 MHz | [05](05_verification.md#l4-spi-controller-against-an-independent-target) |
| Chip-level I2C write | engine 0, open-drain bus, `cocotbext-i2c` target: ACKed write recorded, NACK raises IRQ 0 | [05](05_verification.md#l4-i2c-write-against-an-independent-target) |
| Golden model + assembler | 328 tests pass | [04](04_model.md#reproduce) |
| Formal proofs (k-induction, unbounded) | FIFO (depths 2/4/8), pin ownership and open drain, 2-cycle input latency, divider spacing: all hold | [07](07_formal.md#reproduce) |
| Random lockstep RTL vs model | ~100 seeds run; 1 RTL bug (16-bit shift-count overflow) and 1 spec gap (w1s timing) fixed; with host halt/reload/restart recovery, 20 fresh seeds + regressions clean, every opcode class retiring | [05](05_verification.md#reproduce) |
| **Codec build green (SRAM, codec in engine 1, no CRC in engine 1, 27 ns), the submitted build** | std-cell area 374 088 µm² + macros (33.5 % of 8x4), setup WNS +1.43 ns slow corner, hold +0.109 ns, 5.2 mW, DRC/antenna/LVS 0, precheck and gate-level test pass (run 46576076682, `green-codec1-corner-2026-12-01`) | [10](10_codec.md#one-engine-codec-build-pex_codec1) |
| SRAM build green (64 words, 2 IHP macros, 27 ns), no codec (`green-main-2026-12-01`, fallback) | std-cell area 361 590 µm² + macros 30 481 µm² (32.5 % of 8x4), setup WNS +3.84 ns slow corner, hold +0.085 ns fast corner, 5.0 mW, DRC/antenna/LVS 0, gate-level test pass | [08](08_sram.md#fifth-run-green-at-density-30) |
| First green hardening (FF IMEM, 32 words, 25 ns) | std-cell area 510 487 µm² (42.3 % of 8x4), setup WNS +3.15 ns slow corner, hold +0.11 ns, 8.3 mW, DRC/antenna 0, LVS pass, gate-level test pass | [06](06_hardening.md#the-green-build-in-numbers-exp-imem32-finalmetricsjson) |
| Generic synthesis size | 24,839 cells (core build, before IHP mapping) | [03](03_engine.md#size) |
| Line codec (stretch 2, `PEX_CODEC` build) | USB low-speed packet sent on the chip and decoded by a reference USB decoder, and received from a reference waveform; codec lockstep against the model on 27 codec state registers every cycle; +2,460 cells per engine | [10](10_codec.md#tests) |

## Where things are

```
docs/      isa.md (ISA + timing, normative)  regs.yaml (register map, normative)  regs.md (generated)
src/       synthesizable RTL; pex_csr.v is generated, never edit it
sw/regs/   gen.py (regs.yaml -> pex_csr.v, pex_regs.py, regs.md); run it with /usr/bin/python3 (needs PyYAML)
sw/pexsim  golden model, sw/pexasm assembler, sw/firmware protocol programs (phase 4)
test/      test.py = chip smoke test (also run at gate level); pexhost.py host driver; spi_host.py SPI model; unit/ = L1 benches
guide/     this guide
env.sh     . ./env.sh  sets up PATH and the Python env
```

## How to continue

The plan is `PEX Practical Plan.html` (one folder up from the repo). Phases, in order, with the
rule that nothing in a later tier starts before the earlier one is verified and hardened:
core (2 engines, UART/SPI/I2C, tests, green GDS) → SRAM swap → stretch 1 (4 engines, SPI
peripheral and I2C target firmware) → stretch 2 (line codec, USB; RTL and tests done behind
`HAS_CODEC`, page 10).
Each page ends with a "Next" section saying exactly what comes after it.
