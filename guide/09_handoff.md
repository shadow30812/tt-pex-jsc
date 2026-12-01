# 09 Handoff: carrying on alone

This page is kept up to date after every step, so whenever AI help stops, this is where to
pick up. Read **State right now** first, then do the first unchecked item in **What to do
next**. Every recipe below needs only the tools from [01 Setup](01_setup.md), no AI.
Working with another AI assistant (e.g. Gemini)? Start it with the prompt and file bundles in
[11](11_ai_assistant.md).

---

## State right now

*Last updated 2026-12-01 ~22:00 local: gds run 46674715183 (b238d3e, logic analyzer + bridge tests) passed gds, precheck, gl_test and viewer in 70 min; snapshotted as `green-main-logic-analyzer-2026-12-01` (branch + tag, artifacts in `JSC/green_snapshots/`). Demo video material in `JSC/demo_video/` (script 2:56 with the NEC and playground inserts, silent `draft.mp4`). Why gds now takes ~1 h instead of 3-4 h: detailed routing. The flip-flop IMEM design started with ~49k routing violations and needed ~75 repair rounds (190 min); the SRAM-IMEM design starts at ~26k and needs ~25 (41 min). Runs that still take hours are usually ones that will fail. Earlier:* Last updated 2026-12-01 ~20:45 local: release `v1.0-submission` and the README "Where to look" table are up; playground restyled as a plain waveform-viewer tool; host-free UART-to-SPI bridge (`test_pairs.bridge_uart_spi`, `chain_out`; 27/27 chip tests on FF); browser playground (`playground/`, `pages` workflow, https://shadow30812.github.io/tt-pex-jsc/playground/; it also redeploys the gds viewer at the root after each gds run). Logic analyzer firmware (`logic_analyzer.pex`, 5 words, 5 model tests, chip test `test_logic_analyzer`, exact to the cycle). Next: demo video material (`demo_video/`), theory PDFs rebuild. Earlier:* Last updated 2026-12-01 ~18:15 local: **Stretch 1 is done except Hardcaml (optional) and 4 engines (not feasible).** Since 14:00: firmware for DHT22, TM1637, HD44780 and SDI-12 (twelve protocols); controller-versus-target pair tests, I2C glitch injection with PIN_FILT, I2C multi-controller arbitration (`i2c_write`, chip test `test_pairs.i2c_arbitration`); mutation rerun 28/37 (28 of the 29 that can fail); formal ISA retirement checker (`formal/ret.sby`, F-RET-1..2, BMC depth 12, [07](07_formal.md#isa-retirement-checker)); theory book chapters 12-15 extended and both PDFs rebuilt. 443 model tests, 26/26 chip tests on FF; CI test passes on every build. The chip itself (src/) has not changed since 0dfbe5e. gds run 46642935933 (b2dcfb7, the current test set on that layout) passed gds, precheck, gl_test and viewer and is snapshotted as `green-main-arbitration-2026-12-01` (artifacts in `JSC/green_snapshots/`). The submission bundle is `JSC/submission_<final commit>/`. Earlier:* Last updated 2026-12-01 ~14:00 local: **main is green with WS2812 and the codec.** gds run 46591324206 (0dfbe5e) passed and is snapshotted as `green-main-ws2812-2026-12-01`; the earlier main run 46585564148 (14902f0, NEC) is `green-main-codec1-2026-12-01` (precheck 10/10, GL 12/12). Artifacts for both are in `JSC/green_snapshots/`. The submission bundle is `JSC/submission_0dfbe5e/` (local backup; the competition takes the repo link); `submission_c420129` is the no-codec fallback. Earlier:* Last updated 2026-12-01 ~11:40 local: **flexibility case study done: NEC infrared, firmware only, on the frozen chip** ([docs/case_study.md](../docs/case_study.md); `sw/firmware/nec_tx.pex`, `nec_rx.pex`; 12 model tests, chip test `test_nec_ir` passes on all four builds). Main's gds run 46585564148 (the codec build on `main`) is in progress; when green, snapshot it (recipe G rule 0) and rebuild the submission bundle. Earlier the same day:* Last updated 2026-12-01 ~11:30 local: **the codec is on the chip, and both layouts passed.** The `PEX_CODEC1` build puts the line codec in engine 1, and engine 1 has no CRC unit (guide 10). `sram-codec1-corner` gds run 46576076682 passed gds, precheck and gl_test: setup +1.43 ns (slow corner, 27 ns), hold +0.109 ns, utilisation 33.5 %, 0 DRC/LVS/antenna. It is snapshotted as `green-codec1-corner-2026-12-01` (89e1bb2) and fast-forwarded into `main`. `sram-codec1` (density 30, main's placement) also passed (run 46576077474), but with only +0.32 ns and 1 antenna net; it is the backup, snapshotted as `green-codec1-2026-12-01`. Artifacts for both are in `JSC/green_snapshots/`. Fallback without the codec: `green-main-2026-12-01` (c420129), or `guide/config_sram_nocodec.json` + remove `PEX_CODEC1`. The gds workflow now runs only when chip inputs change (src, info.yaml, docs/info.md, test, macro) and never on tags. Losing branches were deleted 2026-12-01; their commits are kept in `JSC/green_snapshots/deleted_branches_2026-12-01.bundle` (`git fetch <bundle> <branch>:<branch>`).*

| Area | State | Evidence |
|---|---|---|
| Spec (`docs/isa.md`, `docs/regs.yaml`) | ISA v1 frozen, decisions D1–D15 | [03](03_engine.md) |
| RTL (`src/`) | Complete for the core tier: 2 engines, host SPI, pins, CRC, IRQ, barrier, debug | lint clean, Yosys no latches |
| Unit tests (`test/unit`) | 7/7 groups pass | [02](02_blocks.md#reproduce) |
| Chip tests (`test/test.py`) | UART TX (engine 0) decoded by `cocotbext-uart`; SPI controller (engine 1) against `cocotbext-spi`; I2C write (engine 0, open-drain bus in `tb.v`) against `cocotbext-i2c`, ACK and NACK; **SPI peripheral** (engine 0) clocked by `cocotbext-spi` SpiMaster; **I2C target** (engine 1) driven by `cocotbext-i2c` I2cMaster, incl. repeated START and clock stretching; **NEC infrared** TX + RX (case study, `test_nec_ir`); **WS2812** LEDs against datasheet timing (`test_ws2812`); USB LS on codec builds. 28/28 on FF incl. the logic analyzer, pairs (with the UART-to-SPI bridge), reset and host tests (2026-12-01; the CI runs SRAM and SRAM+CODEC1 too) (cocotb 2.1.0) | [03](03_engine.md#reproduce), [05](05_verification.md) |
| Golden model `sw/pexsim`, assembler `sw/pexasm`, firmware programs | Written from the spec only, by a separate agent that never saw the RTL; 448 model tests pass (incl. 5 logic analyzer, 5 I2C controller, 21 codec, 12 NEC, 5 WS2812, 7 host driver, 5 USB device, 12 Wiegand, 12 DHT22, 4 TM1637, 5 HD44780, 8 SDI-12) | `cd sw && ../pex/bin/python -m pytest -q tests` |
| Spec questions (`docs/spec_questions.md`) | 38 places where the spec left a choice; the model's reading is written next to each one | not yet checked against the RTL one by one |
| Random lockstep RTL vs model (`test/lockstep`) | Clean on 20 fresh seeds + regressions, with host halt/reload/restart recovery. Found 2 RTL bugs (shift-count overflow; codec TX buffer), 2 spec gaps (w1s timing, RTL changed; barrier with differing masks, model changed), 3 bench issues; regressions 7, 113, 201, 700996577 | [05](05_verification.md#what-lockstep-has-found-so-far) |
| Hardening (GitHub Actions `gds`) | **SRAM 64-word build green 2026-12-01** (run 46500860635, density 30, 27 ns: 0 DRC/LVS/antenna, setup +3.84 ns, hold +0.085 ns, gl_test pass; [08](08_sram.md)). History: 20 ns: setup fails slow corner (WNS −1.40 ns). 25 ns, FF IMEM 64 words: timing clean but routing pushes the job past GitHub's 6 h limit. Experiments, 2026-11-30: **`exp-imem32` (FF, `IMEM_DEPTH` 32) is GREEN** (run 46358146502, 3 h 53 min: gds, precheck, gl_test pass; only `viewer` failed because GitHub Pages was not enabled; Pages enabled 2026-11-30, source "GitHub Actions", site https://shadow30812.github.io/tt-pex-jsc/). Not merged: 32 words changes the spec (jmp targets reach 63) and lockstep assumes 64, so its `pex` CI fails; all 4 firmware programs fit (largest 24 words). Keep it as the emergency fallback. `exp-density` (`PL_TARGET_DENSITY_PCT` 50) failed on fast-corner hold after 3 h 47 min | `gh run list --repo shadow30812/tt-pex-jsc --workflow gds` |
| Formal (`formal/`) | Proven by k-induction, in CI (`formal/run.sh`, ~1 min): FIFO, pins, divider, **F-RST-1** (no pad driven until PIN_OWNER, real csr + pins), **F-SPI-1..4** (host bridge acts only on complete words of well-formed frames, with right address/data), **F-ISS-1..2** (issue timing of a real engine, all inputs free). Each mutation-tested. **F-CRC-1** (CRC vs long-division spec, BMC, by hand: `sby -f crc.sby`): presets 0, 1, 2, 4, 5 messages ≤ 24 bits (depth 30), preset 3 ≤ 16 bits, free 32-bit config ≤ 10 bits no counterexample through step 12 (solver did not finish in 1 h) | [07](07_formal.md) |
| SRAM IMEM | **On `main` and hardened** (2026-12-01). Two `RM_IHPSG13_1P_64x16_c2` at (452.96, 3.78) and (992.48, 3.78), FS; power by the `Project.ExtendPowerStripes` plugin; `CLOCK_PERIOD` 27 (37 MHz); `PL_TARGET_DENSITY_PCT` 30. Runs 1-4 failed on a few Metal3 wires through macro 0 (fixes and reasons in [08](08_sram.md)); run 5 at density 30 passed. FF build: `cp guide/config_ff.json src/config.json` | [08](08_sram.md) |

## What to do next (in order)

1. [x] Lockstep clean (30 fresh seeds + regressions on the fixed RTL) ([recipe A](#a-a-lockstep-mismatch) for any new failure).
2. [x] Lockstep and model tests in CI (`.github/workflows/pex.yaml`).
3. [x] Get the `gds` workflow green (SRAM build, 2026-12-01, item 7) ([recipe D](#d-hardening-fails)), and note area and slack in [README](README.md).
4. [x] Chip-level UART, SPI and I2C tests against `cocotbext-*` models.
4c. [x] Reset-and-reload (plan 14.7): `test/test_reset.py`, reset at random moments mid-transfer, no pad driven until PIN_OWNER, reload works ([05](05_verification.md#l4-reset-in-the-middle-of-a-transfer-then-reload-plan-147)).
4b. [x] Pairwise concurrency (plan 14.7): `test/test_pairs.py`, 4 pairs with random host traffic, FF and SRAM ([05](05_verification.md#l4-two-protocols-at-once-pairwise-concurrency-plan-147)).
5. [x] Gate-level test green in CI (run 46500860635) (the `gds` workflow runs `test/test.py` on the netlist).
6. [x] Formal properties (page 07): one driver per pad, open drain, FIFOs, divider; reset (F-RST-1), host frames (F-SPI-1..4), issue timing (F-ISS-1..2), CRC equivalence (F-CRC-1).
7. [x] SRAM IMEM (page 08). **Green: run 5 `sram-gds-d30` (46500860635), merged into `main` 2026-12-01.** Run 3 (46428739001) met timing but failed on 55 routing shorts from
   Metal3 congestion ([08](08_sram.md#third-run-46428739001-congestion-not-the-strip)). Run 4 = three
   placement densities in parallel: `sram-gds` 40 (46472982886), `sram-gds-d35` 35 (46472990409),
   `sram-gds-d50` 50 (46472998442). **d40 failed** (8 Metal3 shorts, 2 nets through macro 0, GRT overflow 4242). **d35 failed** (2 h 10 min): GRT Metal3 overflow 1063 (5920 at
   density 60) and 20 shorts, all on one net (`_06133_`, a `buf_1` at x 31 um driving NOR gates at
   x 1110 um) that the detailed router pushed through macro 0. All I/O pins sit on the top edge at
   x 30-191 um, so pin signals cross the whole 1724 um die on Metal3, the only horizontal layer.
   Run 5 (2026-12-01 ~01:30 local), each = d35 config + `main` merged (final RTL with the barrier
   fix, so a green one is submittable): `sram-gds-left` macros at x 3.36 / 273.12 near the I/O
   (46500846567), `sram-gds-corner` x 3.36 / 1442.08 (46500853554; every failure so far, runs 2-4, is
   Metal3 wires crossing macro 0 in the middle of the bottom band; with the macros flush
   against the die edges no net has to cross one), `sram-gds-d30` density 30
   (46500860635). Keep a green one (snapshot first, recipe G rule 0); then merge it into `main`
   (that makes the SRAM the hardened build; FF stays selectable by leaving out `PEX_SRAM`). If it fails, read `GDS_logs` (`runs/wokwi/45-openroad-detailedrouting/*.drc`, `56-openroad-stapostpnr/summary.rpt`, `*/max.rpt`). **Keep `IMEM_IMPL="FF"` building and tested at all times**; if
   the SRAM misbehaves, switch back with one parameter.
8. [ ] Submit ([checklist](#submission-checklist)).
9. Stretch 1: more firmware, 4 engines if area allows. Firmware does not change the chip, so
   it runs alongside 3–8.
   - [x] SPI peripheral (`sw/firmware/spi_periph_m0.pex`): model tests and chip test
     `test_spi_peripheral` pass, FF and SRAM ([05](05_verification.md#l4-spi-peripheral-clocked-by-an-independent-controller-stretch-1)).
   - [x] UART RX on the chip: runs in `test_pairs.uart_full`.
   - [x] I2C target (`sw/firmware/i2c_target.pex`): write, read, repeated START, clock
     stretching; model tests and chip test `test_i2c_target` pass ([05](05_verification.md#l4-i2c-target-driven-by-an-independent-controller-stretch-1)).
   - [x] Controller-versus-target concurrency (plan 14.7): `test_pairs.spi_ctrl_periph` and
     `test_pairs.i2c_ctrl_target`, both ends of the bus as PEX firmware on one chip; I2C glitch
     injection under 50 ns with PIN_FILT (`test.py::test_i2c_glitch`) ([05](05_verification.md#l4-two-protocols-at-once-pairwise-concurrency-plan-147)).
   - [x] Mutation sample: seed 1 rerun at e111dff, 28/37 killed, 28/29 that can fail
     (`test/mutation/results_1.md`).
   - [x] ISA retirement checker (formal): `formal/ret.sby`, `check_ret.sv`, F-RET-1..2, BMC
     depth 12 from reset with any program; two planted bugs caught at step 4 ([07](07_formal.md#isa-retirement-checker)).
     Not covered: WAIT, PUSH/PULL, pin/STATUS sources, autopush/autopull, osr_cnt.
   - [x] I2C arbitration loss: `i2c_write` reads SDA back after every bit (any number of bytes,
     last-byte flag); model tests for 3 start offsets and a loss in the address byte, chip test
     `test_pairs.i2c_arbitration` with one controller per engine on one bus. Not done: detecting
     a bus that is already busy.
   - [ ] 4 engines: not feasible on 8x4 as the engine stands (2026-12-01). Generic Yosys:
     4 engines 35,669 cells (+89 %), and 29,607 even with no CRC units. That is more than the
     24,587-cell codec build that already failed routing. It would need a much smaller engine
     (for example a 32-word IMEM, 2-deep FIFOs, no CRC and no timer) and a new gds campaign.
10. [x] Lockstep volume toward 10 M retirements: `test/lockstep/volume.py`, **run from a git
    worktree at a fixed commit** (see its docstring; an edit during a run changed what later
    seeds tested and produced 45 false failures). Chunk 1 (worktree at 2c1806d, 2026-11-30):
    468 seeds, 2.46 M retirements, 24 M cycles, 1 real failure (seed 700996577, barrier with
    differing masks, [05](05_verification.md#what-lockstep-has-found-so-far) #6, model fixed).
    Chunk 2 (worktree at 01b03bb, JOBS=4, stopped after ~1 h to fix what it found): 1530 seeds,
    7.60 M retirements, 2 failures, one RTL bug (seeds 2974239515 and 1115662597: a host TX FIFO
    write in the same cycle as a chained push was lost; [05](05_verification.md#what-lockstep-has-found-so-far)
    #8, `pex_fifo` now has two push ports). Total 1998 seeds, 10.06 M retirements, but chunk 2
    ran on the pre-fix RTL. Chunk 3 (worktree at 85d9fc0, the FIFO fix): 1373 seeds, 7.36 M
    retirements, 1 failure, a model/spec gap (seed 530883849, CRC width change without init,
    [05](05_verification.md#what-lockstep-has-found-so-far) #9, model fixed). Grand total 3371
    seeds, 17.4 M retirements; the RTL has had no new bug in chunk 3.
    Chunk 4 (worktree at 25f17b4, 2 h): 1460 seeds, 7.85 M retirements, 2 failures with one
    cause, a spec gap fixed in RTL and model (seeds 4271486750, 4166433136: a halted engine
    waiting at `sync` kept its arrival bit, and a host IMEM write changed the RTL's mask;
    [05](05_verification.md#what-lockstep-has-found-so-far) #10). Grand total 4831 seeds,
    25.2 M retirements. Chunk 5 (worktree at e1677b0, the barrier fix, `PEX_SRAM=1`): 1938
    seeds, 10.03 M retirements, **0 failures**. Grand total 6769 seeds, 35.2 M retirements.
    Chunk 6 (same commit, flip-flop IMEM): 1918 seeds, 10.02 M, **0 failures**. **Done**: two
    clean chunks in a row, one per IMEM build. Grand total 8687 seeds, 45.2 M retirements.
    Rerun a chunk only if the RTL changes.
    Next chunks: a fresh worktree at the latest `main` (`git worktree add <dir> main`), then
    `JOBS=4 HOURS=2 python -u volume.py` there; add each chunk's totals here.
11. Stretch 2, line codec (isa.md section 13, `HAS_CODEC`, default 0 so the core build is
    unchanged):
   - [x] Spec (isa.md 13, regs.yaml CDC_*), model (`sw/pexsim/codec.py`), assembler
     (`in/out codec`, `codec hunt|rxoff|eop|line`, events `txidle`..`rxbyte`), model tests
     `sw/tests/test_codec.py` against USB low-speed, Manchester and CAN-style references
     (mutation-checked).
   - [x] RTL `src/pex_codec.v` behind `HAS_CODEC` (`make CODEC=yes`, `PEX_CODEC=1` for
     lockstep), chip test `test_usb_ls` (TX decoded by the reference USB decoder, RX from a
     reference waveform), codec lockstep comparing 27 codec registers every cycle; in CI.
     Found 1 RTL bug on the way (a blocked `out codec` corrupted the TX buffer) ([10](10_codec.md)).
   - [x] Codec on the chip (2026-12-01). Codec in both engines failed routing twice. Codec in engine 1 only, with no CRC unit in engine 1 (`PEX_CODEC1`, +7 % cells), passed on both layouts; the corner layout is on `main` (+1.43 ns setup) ([10](10_codec.md#one-engine-codec-build-pex_codec1))..
   - [x] USB low-speed device firmware: `usb_dev` + `usb_crc`, against a reference USB host
     (chip test `test_usb_dev`).
   - Not built: 10BASE-T and USB full speed (sampling, host-link throughput, analog; reasons in
     [10](10_codec.md#ethernet-and-usb-what-is-in-reach)).

12. Submission polish (gap list from checking the bundle against the plan and the challenge
    page, 2026-12-01):
   - [x] Flexibility case study (plan 15.7): NEC infrared ([docs/case_study.md](../docs/case_study.md)).
   - [x] README rewritten (overview, protocols, layout figure, verification summary);
     [docs/verification.md](../docs/verification.md) (bugs by method);
     [docs/ai_use.md](../docs/ai_use.md); RP2350 host driver `sw/host/pex_host.py` (tested
     against the model, `sw/tests/test_host_driver.py`) with demo-board glue
     `sw/host/board_tt.py`; [docs/bringup.md](../docs/bringup.md).
   - [x] Write-up with waveform figures (`docs/writeup.md`); coverage (78.9 % lines/branches,
     58.3 % toggles) and mutation (seed 1: 21/37 killed, then 28/37 after the gap tests, 28/29 that can fail) in `docs/verification.md`; WS2812
     demo; beginner theory book `theory/` (19 chapters, `python3 theory/build.py`).
   - [x] Tests for the mutation survivors, then `mutate.py --seed 1` rerun: 28/37 killed
     (`test/mutation/results_1.md`).
   - [x] Logic analyzer (`logic_analyzer.pex`, chip test `test_logic_analyzer`), UART-to-SPI
     bridge (`test_pairs.bridge_uart_spi`), browser playground (`playground/`)
   - [ ] More demos (SWD); rebuild the submission bundle for the final `main`
     after each green gds run.

---

## Who is right when things disagree

```
docs/isa.md + docs/regs.yaml   (the spec: always wins)
        │
        ├── sw/pexsim  (golden model, Python, readable)
        └── src/*.v    (RTL)
```

When the RTL and the model disagree, neither is right by default. Read the relevant isa.md
section. If the spec decides it, fix whichever one is wrong. If the spec does not decide it,
choose, **write the choice into isa.md**, then make both match. Never change the model only
so a test passes.

## Recipes

### A. A lockstep mismatch

```bash
. ./env.sh
cd test/lockstep
SEED=7 CYCLES=6000 python -m pytest -q -k one       # replay exactly
```

1. The error line says what differed: pads, which engines retired in a cycle, or the state
   (`pc x y isr osr isr_cnt osr_cnt flag`) after a retirement, with the instruction word.
   The log also prints both programs and both engine configs.
2. Decode the instruction word with isa.md table 5.1 (`[15:12]` opcode, `[11:8]` D/S,
   `[7:0]` operand), and look up what both sides say.
3. To look closer, write a small pexsim script (`sw/README.md`, "pexsim API") that loads the
   same program and config and prints state per cycle. For the RTL, add `waves=True` to the
   runner in `test_lockstep.py` and open the result in GTKWave.
4. Decide from the spec (above), fix, rerun **that** seed, then run 10 fresh seeds.
5. Add a short directed test for the case to `sw/tests/` (model) and, if it was an RTL bug,
   note it in the guide's bug list.

Everything found so far, and how each was decided, is in [05](05_verification.md#what-lockstep-has-found-so-far).
When a seed finds something, add it to `REGRESSION` in `test/lockstep/test_lockstep.py`.

### B. Add a protocol

A protocol is **firmware only**: no RTL change. If it seems to need one, it is an ISA change
(recipe C) and belongs after submission.

1. From the datasheet, draw one bit (or one byte) of the waveform: which pins, which edge
   samples, minimum and maximum times.
2. Choose the pins (G0–G7 if a line must be open drain or bidirectional; G8–G12 input only;
   G13–G23 output only) and the tick length: CLKDIV = fclk / (ticks per bit × bit rate).
3. Write `sw/firmware/<name>.pex`, starting from the closest existing program. The rules
   are in `sw/README.md`, "Adding a protocol program". The latencies trip people up: pad
   output is 2 cycles after the tick, input is 2 cycles (plus the filter length) late.
4. Assemble with the timing checker until every path says `ok`:
   `cd sw && ../pex/bin/python -m pexasm firmware/<name>.pex -o firmware/<name>.hex --timing --fclk 50e6`
5. Test on the model first (`sw/tests/test_e2e.py` shows UART, SPI and I2C), with the
   external device written in Python. This takes seconds per run.
6. Test on the RTL: copy `test/test.py`'s UART test, load your `.hex`, configure it from
   the `_config.py`, and check the pins with an independent model (`cocotbext-*`), not your
   own decoder. `cd test && make` runs it. Push, and the `gds` workflow repeats it at gate
   level.

### C. Change the ISA by hand

Only if a protocol is impossible without it. The order matters:

1. `docs/isa.md`: write the new behaviour exactly (encoding, timing, flags, traps).
2. `sw/pexsim/engine.py`: the opcode's `execute` branch (and `trap` decode). Add a
   directed test in `sw/tests/test_opcodes.py` with the expected values worked out by hand
   from isa.md, **not** by running the model.
3. `sw/pexasm/asm.py`: the mnemonic and its encoding, plus a test in `test_pexasm.py`.
4. `src/pex_engine.v`: the same case in the big `always @(*)` block (next-state values and
   `blocked`), plus `illegal` if the encoding was a trap before. Side effects outside the
   engine must be gated by `retire`.
5. `test/lockstep/progs.py`: let the generator emit the new encoding.
6. Run everything: `sw` tests, unit tests, `cd test && make`, lockstep.

New registers: edit `docs/regs.yaml`, then run `/usr/bin/python3 sw/regs/gen.py`. It
regenerates `src/pex_csr.v`, `sw/regs/pex_regs.py` and `docs/regs.md`. Never edit those three
by hand (CI runs `gen.py --check`). pexsim has its own small copy in `sw/pexsim/regs.py`,
which you do update by hand.

### D. Hardening fails

```bash
gh run list --repo shadow30812/tt-pex-jsc --limit 5
gh run view <run-id> --repo shadow30812/tt-pex-jsc --log-failed | less
```

Download the artifact (`gh run download <run-id> --repo shadow30812/tt-pex-jsc`) for the
full reports.

| Symptom | Usual fix |
|---|---|
| Setup violations (negative slack) | Done once (2026-11-29): 20 → 25 ns. If 25 ns still fails, the next steps are 30 ns, or `IMEM_DEPTH` 32 (fewer flops, less congestion, shorter wires). Read the worst path in the STA report. Usually it is the engine's decode → next PC → IMEM address path. Add a register stage there, or raise `CLOCK_PERIOD` in `src/config.json` (20 → 25 ns, i.e. 40 MHz; protocols only care about CLKDIV) |
| Placement or routing fails, or utilisation is too high | Lower `IMEM_DEPTH` (64 → 32) or `FIFO_DEPTH` in the top-level parameters, or set `HAS_CRC=0` on one engine |
| SRAM build fails early at macro placement or PDN | Instance names in `MACROS` must equal the flattened names: check with `yosys -p "read_verilog -sv -DPEX_SRAM -Isrc <files> src/sram_bb.v; hierarchy -top tt_um_shadow30812_pex; proc; flatten; select -list t:RM_IHPSG13_1P_64x16_c2"`. `PDN_MACRO_CONNECTIONS` takes regexes (brackets as `\\?\[`). The stripe step's log is `runs/wokwi/*-project-extendpowerstripes`; afterwards IR drop must say all shapes on VPWR/VGND are connected |
| Routing DRC errors ("N Routing DRC errors found") | Recipe [G](#g-routing-shorts-from-congestion-sram-build-runs-3-and-4) |
| `gds` cancelled at exactly 6 h (`The operation was canceled`) | GitHub-hosted job limit, can't be raised. Cut routing time: lower `PL_TARGET_DENSITY_PCT`, `IMEM_DEPTH` 32, or the SRAM IMEM (removes ~2000 flops). The step timing is in the log: grep `VERBOSE  Running '` |
| Every workflow fails in 0 s with `startup_failure` ("workflow file issue") | Check `gh api repos/shadow30812/tt-pex-jsc/actions/permissions`. On 2026-11-29 it had become `allowed_actions: local_only`, which blocks `actions/checkout` and the TT actions; set back with `gh api -X PUT repos/shadow30812/tt-pex-jsc/actions/permissions -F enabled=true -f allowed_actions=all`. Startup failures can't be re-run: `gh workflow run <name>.yaml --ref main` |
| Formal job: `API rate limit exceeded` in setup-oss-cad-suite | The action needs `github-token` (now set in `pex.yaml`) |
| Precheck fails | The message names the rule (pins, `info.yaml` fields, file names); fix that file |
| Gate-level test fails, RTL passes | Usually a missing reset (X at start) or a timing-dependent testbench. Look for X on the first divergent signal in the gate-level VCD |
| `docs` workflow fails | `docs/info.md` or `info.yaml` incomplete |

### G. Routing shorts from congestion (SRAM build, runs 3 and 4)

**Rule 0: the moment a `gds` run is green (gds, precheck, gl_test), snapshot it before anything
else**, then merge or experiment:

```bash
git fetch origin
git branch green-sram-<date> <green-sha> && git tag green-sram-<date> <green-sha>
git push origin green-sram-<date> && git push origin refs/tags/green-sram-<date>
gh run download <run-id> --repo shadow30812/tt-pex-jsc -n tt_submission -D ../green-sram-<date>
```

Write the branch name and run id into "State right now".

**Diagnose.** Download `GDS_logs` (`gh run download <run-id> --repo shadow30812/tt-pex-jsc -n GDS_logs`, about
360 MB zipped) and read, in this order:

| File (under `runs/wokwi/`) | Look for |
|---|---|
| `45-openroad-detailedrouting/tt_um_shadow30812_pex.drc` | each violation's net, layer and box (`grep -A2 "violation type"`) |
| `40-openroad-globalrouting/*.log`, last "Final congestion report" | "Total Overflow" per layer; Metal3 is the only horizontal routing layer (TT allows Metal2–Metal4) |
| `29-openroad-globalplacement/*.log`, `GPL-0019` | utilization; the density target must stay above it (29.9% in run 3) |
| `56-openroad-stapostpnr/summary.rpt` | setup / hold worst slack per corner |

Shorts on nets that don't connect near a macro but run *through* it mean congestion (the router
had nowhere legal left). Shorts all on one net next to a macro mean a trapped net (run 2, page 08).

**The ladder.** All edits are in `src/config.json` on the SRAM branch (`sram-gds`). Run
several rungs at once on separate branches: each push to a branch starts its own `gds` run,
and free runners run in parallel (`git switch -c sram-gds-<variant>`, edit, commit, push).
Delete the losing branches afterwards (`git push origin --delete <branch>`).

1. `PL_TARGET_DENSITY_PCT`: lower spreads cells and wiring over the whole die. Floor:
   just above utilization (~32). Run 4 tries 35, 40, 50.
2. Timing fails after spreading (negative setup slack in `summary.rpt`, slow corner):
   raise `CLOCK_PERIOD` (27 → 30 ns) and set `clock_hz` in `info.yaml` to match
   (30 ns = 33333333). Tests and firmware need no change: every divider is computed from `f_clk`.
3. Still shorts: move the two macros to the bottom corners so they stop blocking Metal3 in the
   busiest middle region. A macro's `location` x must be `3.36 + 44.96 * n` (its power columns
   then sit under the PDN stripes; `PDN_VPITCH` 44.96 = 4 x 11.24); the macro is 236.8 x 64.36 µm
   and the die 1724.16 µm wide. Left: n = 0 → x 3.36 (check it is inside the core area, else
   n = 1 → 48.32). Right: n = 32 → x 1442.08 (ends at 1678.88). **Move the
   `ROUTING_OBSTRUCTIONS` with them**: each macro has four entries whose x range is
   `x .. x + 236.8` (Metal4 from y 0 to 68.14, Metal1–3 from y 0 to 3.78). Keep y 3.78 and
   orientation FS. Not tried yet: check the first run's PDN and IR-drop steps.
4. Still shorts: in the same file, `GRT_LAYER_ADJUSTMENTS` (one value per layer, Metal1 first;
   currently all 0) - raising the Metal3 entry to 0.2–0.4 makes global routing treat Metal3 as
   fuller, so it spreads horizontal wires before detailed routing. Not tried yet; may also
   just move the shorts.
5. Still failing: cut wiring in the RTL. From the routed DEF
   (`45-openroad-detailedrouting/*.def`) list the longest nets; long horizontal nets between
   the two engines' halves (host register read-back, pin crossbar) are candidates for
   restructuring. Slow, about a day.
6. Last resort: the FF build (main, no `PEX_SRAM`), which routes cleanly at 25 ns but ran into
   GitHub's 6 h limit. Lower its density as in rung 1, or run the workflow on a self-hosted
   runner (no 6 h limit; repo Settings → Actions → Runners → New self-hosted runner, then
   `runs-on: self-hosted` in `.github/workflows/gds.yaml`; allow only pushes, and require
   approval for outside pull requests, since the repo is public).

### F. SRAM IMEM: how to do it (phase 8)

Facts checked so far:

- IHP has no open SRAM compiler, only fixed macros. The open PDK has
  `RM_IHPSG13_1P_64x16_c2` (64 words x 16 bits, single port): exactly one engine's IMEM.
  The list is in `ihp-sg13g2/libs.ref/sg13g2_sram/lef/` of
  [IHP-Open-PDK](https://github.com/IHP-GmbH/IHP-Open-PDK).
- SG13CMOS5L (our process) uses the same SRAM library: `ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram`
  is a symlink to the sg13g2 one.
- A Tiny Tapeout IHP project has already used a macro:
  [urish/ttihp-sram-test](https://github.com/urish/ttihp-sram-test). Copy its pattern:
  macro GDS, LEF and lib files in `macro/<name>/`, a `MACROS` block in `src/config.json`
  with a fixed `location` and `orientation` per instance, its `src/pdn_cfg.tcl` for the
  macro power straps, and the macro's Verilog model in `src/` for simulation.

Macro ports (from its Verilog model): `A_CLK`, `A_MEN` (enable), `A_WEN`, `A_REN`,
`A_ADDR[5:0]`, `A_DIN[15:0]`, `A_DOUT[15:0]` (synchronous, registered read, like ours),
`A_DLY` (tie to 1, as the TT example does). It is **single port**, but the host only writes
an IMEM while its engine is halted, so the wrapper can share the address:
`A_ADDR = we ? waddr : raddr`, `A_WEN = we`, `A_REN = ~we`, `A_MEN = 1`. While a word is
being written the read output is stale, which doesn't matter because the engine is halted
and re-reads IMEM[PC] on the next cycle.

Done (2026-11-30, branch `sram-imem`): the RTL, models and tests, see [08](08_sram.md). Remaining: the hardening steps in 08 "Next". Original plan: add the `IMPL == "SRAM"` branch in `src/pex_imem.v` (one macro per engine; same
registered-read timing, check the macro's read latency in its Verilog model), set
`IMEM_IMPL="SRAM"` in the top level, add both instances to `MACROS`, harden, and run the
**same** tests (unit, lockstep, chip tests, gate level). If anything fails, recipe E.

### E. SRAM misbehaves

Set `IMEM_IMPL="FF"` in `src/tt_um_shadow30812_pex.v`, push, and you are back on the
flip-flop build that already passed everything. Lower `IMEM_DEPTH` if it doesn't fit.

---

## Submission checklist

- [ ] `gds`, `test`, `docs` and `pex` workflows green on the commit you submit, and that commit saved on its own `green-*` branch and tag (recipe G, rule 0). Done: **c420129 on `main`** (`green-main-2026-12-01`, all four workflows green). Commits after it are docs-only (`[skip ci]`); redo if anything outside docs changes
- [ ] `info.yaml`: title, author, description, pinout, `tiles: 8x4`, `clock_hz`
- [ ] `docs/info.md`: how it works, how to test, external hardware
- [ ] Gate-level test passes
- [ ] The guide's README results table is current
- [ ] Submit on the Tiny Tapeout site and the competition's entry form (you do both; check
      the competition page for its exact requirements before 2027-01-18)

## Commands in one place

Each line starts from the repo root.

```bash
. ./env.sh                                              # every new shell, from the repo root
/usr/bin/python3 sw/regs/gen.py --check                 # registers in sync
cd test/unit && python -m pytest -q                     # L1 unit benches
cd test && make                                         # chip smoke test (UART)
cd sw && ../pex/bin/python -m pytest -q tests           # model + assembler
cd test/lockstep && SEEDS=8 CYCLES=6000 python -m pytest -q   # random lockstep
sh formal/run.sh                                        # formal proofs
```
