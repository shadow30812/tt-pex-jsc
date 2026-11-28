# 05 Verification

Levels (plan section 9):

| Level | What | Where | State |
|---|---|---|---|
| L1 | Each infrastructure block against a small Python reference | `test/unit` ([02](02_blocks.md)) | done |
| L2 | Model directed tests: every opcode, timing rule and corner case | `sw/tests` ([04](04_model.md)) | done (model side) |
| L3 | Random lockstep: RTL against the model, random programs | `test/lockstep` | running clean |
| L4 | Protocols against third-party models (`cocotbext-uart/spi/i2c`) | `test/test.py` | UART and SPI controller pass; I2C next |
| L5 | Gate level: L4 smoke test on the hardened netlist | `gds` workflow | with hardening (06) |
| F | Formal properties | page 07 | planned |

---

## Theory: random lockstep

Directed tests check the cases someone thought of. **Constrained-random** testing generates
legal but arbitrary programs, configurations and traffic, so it reaches combinations nobody
listed: a side-set during a blocked `pull` while the host writes IRQ_FLAGS. Random stimulus
needs an automatic answer key, and the golden model provides it.

**Lockstep** means the two run cycle by cycle and are compared as they go, rather than only
at the end. The first difference is caught on the cycle it happens, with the instruction
that caused it, instead of thousands of cycles later as wrong output data.

How `test/lockstep/lockstep.py` does it:

1. The model's cycle 0 is the first cycle the RTL's synchronized reset is low. Every cycle
   the bench checks the RTL's `tstamp` equals the model's cycle count, so it can never
   silently slip out of step.
2. All host traffic goes through the real SPI bridge on the RTL. The bench watches the
   bridge's internal strobes (register write/read, program load, FIFO push/pop) and makes the
   same access on the model *in the same cycle*. The model does not need to model SPI.
3. Every cycle it compares the pads (`uo_out[7:1]`, `uio_out`, `uio_oe`) and which engines
   retired an instruction. The cycle after each retirement it compares the architectural
   state (`pc x y isr osr isr_cnt osr_cnt flag`).
4. Programs (`progs.py`) contain only legal encodings, 4–32 words, padded to the full IMEM
   with `jmp 0`. Configs, pin owners, open-drain, IRQ enables, dividers and pad inputs are
   random. Deadlocks are allowed: if both sides deadlock on the same cycle, that is a match.

Because the bench reads RTL internals, it only runs on RTL, never at gate level.

### Design choices

| Choice | Alternatives | Why | Cost |
|---|---|---|---|
| Replay the bridge's strobes into the model | Model the SPI bridge in pexsim | The bridge already has its own L1 bench; the model stays independent of it | The bench depends on bridge signal names |
| Compare every cycle | Compare only final FIFO data | Points at the first wrong cycle and instruction | The model must be cycle-exact (it is) |
| Random seeds by default, fixed with `SEED=` | Fixed seed list | Every CI run explores new cases; any failure replays exactly | A rare bug can show up on one CI run and not the next (the seed is in the log) |

## What lockstep has found so far

| # | Found | Verdict | Fix |
|---|---|---|---|
| 1 | Model "stayed" on the retired PC | bench bug | compare the RTL PC with the model's `next_pc` |
| 2 | ISR after `in tstamp` off by one | bench bug: model started one cycle late | start from the synchronized reset; check TSTAMP every cycle |
| 3 | Model retired at PC 28, RTL did not | spec: IMEM is undefined until loaded (X in the RTL, 0 in the model) | isa.md 2 now says the host must load every reachable word; the bench loads all 64 |
| 4 | Seed 113: after `out pindirs, 16` with an empty OSR, RTL `osr_cnt` = 0, model 16 | **RTL bug** | `min(16, cnt + n)` was computed in 5 bits, so 16 + 16 wrapped to 0 and an empty OSR looked full. The same bug was in IN's `isr_cnt`. Fixed with a 6-bit sum (`sat16` in `pex_engine.v`) |

Bug 4 is the kind lockstep exists for. Lint was clean (every operand really was 5 bits), the
UART test never shifts 16 bits into an empty OSR, and nobody would have written a directed test
for it. Seeds that found something are kept in `REGRESSION` in `test_lockstep.py` and run every
time.

## Reproduce

```bash
. ./env.sh
cd test/lockstep
python -m pytest -q                                     # regression seeds + 4 random, ~1 min
SEEDS=10 CYCLES=20000 python -m pytest -q               # longer
SEED=7 CYCLES=6000 python -m pytest -q -s -k one        # replay one seed; -s shows "N retirements compared"
```

## Next

- Coverage: count which opcodes and blocking cases actually retired across seeds, and bias
  the generator towards those that rarely do (deadlock-prone programs retire little).
- L4: I2C chip-level test with `cocotbext-i2c` (SPI done, below).

## L4: SPI controller against an independent target

`test_spi_controller` in `test/test.py` loads `sw/firmware/spi_ctrl_m0` (written and assembled
by the model agent, timing-checked at 4 ticks per SCK) into **engine 1**. SCK is on G14, MOSI
on G15, MISO on G8, and chip select on G16, driven by the host GPIO register. The target is
`cocotbext-spi`'s `SpiSlaveLoopback`, which returns each frame's MOSI byte on MISO during the
next frame. So one run checks the MOSI waveform (the target decodes it) and MISO sampling (the
engine's RX FIFO gets the echo). It passed on the first run at 3.125 MHz SCK.

The bench needed G8 as its own 1-bit reg so a bus model can drive it: `tb.v` now has `g8` and
`ui_hi[7:4]`.
