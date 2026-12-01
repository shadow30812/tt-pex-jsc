# 05 Verification

Levels (plan section 9):

| Level | What | Where | State |
|---|---|---|---|
| L1 | Each infrastructure block against a small Python reference | `test/unit` ([02](02_blocks.md)) | done |
| L2 | Model directed tests: every opcode, timing rule and corner case | `sw/tests` ([04](04_model.md)) | done (model side) |
| L3 | Random lockstep: RTL against the model, random programs | `test/lockstep` | running clean |
| L4 | Protocols against third-party models (`cocotbext-uart/spi/i2c`) | `test/test.py`, `test/test_pairs.py`, `test/test_reset.py` | UART TX, SPI controller, I2C write (ACK and NACK); 6 concurrent pairs incl. full-duplex UART and controller-vs-target SPI and I2C on one chip; I2C under 50 ns glitches with PIN_FILT; reset mid-transfer and reload |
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
   random.
5. Random programs often block for good (a `wait` on a flag nobody sets, a `sync` whose
   partner never arrives, `halt`). When an engine has not retired for 1500 cycles, the host
   **recovers** it: halt, sometimes load a new program and config, PC = 0, maybe X, restart,
   clear STATUS, run. This keeps engines busy and puts halt, register writes while halted,
   restart and program reload (the plan's reset-reload test) under lockstep too.
6. At the end it logs `COVERAGE`: retirements per opcode. Without recovery, some seeds retired
   only 7 instructions; with it, 2,500–6,000 per seed, and every opcode class except CODEC
   (which traps unless the codec is built) retires across a handful of seeds. With
   `PEX_CODEC=1` the bench builds the codec, adds codec instructions and links, and also
   compares the codec's state every cycle (page [10](10_codec.md#tests)).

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

| 5 | Seeds 201–204 (after adding host recovery): RTL divider one tick ahead of the model after a `CTRL.restart` | **spec gap, RTL changed** | The generated register block made w1s triggers (restart, div_restart) registered pulses, so they acted one edge after the write; every other host write acts at its own edge. isa.md 9 now says all effects of a host write land at the write's edge, and `gen.py` emits w1s pulses combinationally |
| 6 | Volume run, seed 700996577 (cycle 25224 of 20000-cycle seeds): engine 0 `sync 0b0011`, engine 1 `sync 0b0101` (names engine 2, which does not exist). The model released both, the RTL only engine 0 | **spec gap, model changed** | isa.md 8 said "all of them are released" without saying whose mask counts. Decided: an engine is released only when every engine in its own mask has arrived, so a retired `sync m` guarantees all of m arrived; the RTL already did this. Model test `test_sync_named_by_another_mask_waits_for_its_own` (fails on the old model); the seed is now a regression (20000 cycles) |
| 7 | Codec lockstep (`PEX_CODEC=1`): a blocked `out codec` ORed undefined data into the codec's TX buffer | **RTL bug** | Page [10](10_codec.md#tests) |
| 8 | Volume run 2, seeds 2974239515 (`mov y, status`: RTL TX level 1, model 2) and 1115662597 (engine 1's `pull` stalled in the RTL only) | **RTL bug** | A TX FIFO has two writers: the host and the previous engine's `push` with chain. The RTL FIFO had one push port (`chain_in_push \| h_txfifo_we`, chained data chosen), so a host word written in the same cycle as a chained push was lost. `pex_fifo` now has a second port `push2` (the host): the chained word goes in first, then the host's if there is room once that edge's pop and push are counted, as the model and spec_questions Q22 already said. Formal F-FIFO-1..3 extended to both ports; unit bench drives both; both seeds are regressions |
| 9 | Volume run 3, seed 530883849: `mov osr, ::crc` gave 0x0100 in the RTL, 0x2110 in the model (CRC result 0x0001 vs 0x1021) | **spec gap, model changed** | CRC-16/CCITT left R = 0x1021, then the parity preset (W = 1) ran without `crc init`. The RTL ignores R's bits at or above W in `result` and `check`; the model used the whole R. isa.md 11 now says so (and to `crc init` after a configuration change); model test `test_width_change_without_init_hides_upper_bits` fails on the old model; the seed is a regression |
| 10 | Volume run 4, seeds 4271486750 and 4166433136 (1460 seeds, 7.85M retirements, both the same cause): engine 0's `sync` naming engine 1 retired in the model, stalled in the RTL | **spec gap, RTL and model changed** | Engine 1 was waiting at `sync 0b1110` (names engines that do not exist) when the bench's recovery halted it and loaded a new program. Both sides kept engine 1's arrival bit through the halt, so it counted for engine 0. But the RTL takes the mask from the current instruction, so the new IMEM word changed engine 1's mask and released it; the model had latched the mask. isa.md 8 now says a halted or disabled engine has not arrived (its bit clears; it arrives again when the `sync` is re-attempted on resume); a release already granted is kept. RTL: `sync_arrived = sync_arr & running`, cleared while not running. Model test `test_sync_halted_engine_has_not_arrived` fails on the old model; both seeds are regressions |

**Volume totals.** Six chunks of `volume.py` (20000-cycle seeds, 4 in parallel, each from a
frozen worktree): 8687 seeds, 45.2 M compared retirements. Chunks 1-4 found #6, #8, #9 and
#10 above, each rarer than the last. Chunks 5 and 6, on the final RTL (e1677b0), were clean:
SRAM IMEM 1938 seeds / 10.03 M retirements, FF IMEM 1918 seeds / 10.02 M. Volume stopped there
(two clean chunks in a row, one per IMEM build); new directed tests now find more than more
random seeds.


### Found by the concurrency tests

| # | Found | Verdict | Fix |
|---|---|---|---|
| 6 | `test_pairs.uart_full`, SEED=9: one received UART byte (0x8b) missing, about 1 run in 10 | **RTL bug in the host bridge** | A `fifo_rx` frame of n words popped n + 1: after each word the bridge loaded the next one (so its first bit is ready on MISO) and popped it at once. When the frame ended there, that word was gone. It only bit when a byte arrived in the ~2 µs before a frame ended. Now the bridge shows the next word but pops it only when the host clocks its first bit, and the empty-FIFO err is set at that point too (it used to be set after the last word of every frame that emptied the FIFO). New unit test `fifo_rx_pops_only_words_read` (fails on the old RTL) |

How it was found: a passive cocotb watcher on the RX FIFO's push and pop showed the byte
pushed at 538.9 µs and popped 0.3 µs later, at the end of the host's 1-word read frame. Adding
host reads to debug made it pass, because the timing moved; only passive watchers keep a
timing bug reproducible.

Why the formal proof did not catch it: F-SPI-4 was written to match what the RTL did ("a pop
after the level byte and after each word") instead of what `regs.yaml` says (n words read, n
words popped). The property has been rewritten from the spec and fails on the old RTL (bounded
counterexample at depth 80). Lesson kept in 07: write every property from `docs/`, never from
the RTL.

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
- L4 more firmware on the chip: UART RX (needs a UART source model driving G8), SPI and I2C
  reads.

## L4: SPI controller against an independent target

`test_spi_controller` in `test/test.py` loads `sw/firmware/spi_ctrl_m0` (written and assembled
by the model agent, timing-checked at 4 ticks per SCK) into **engine 1**. SCK is on G14, MOSI
on G15, MISO on G8, and chip select on G16, driven by the host GPIO register. The target is
`cocotbext-spi`'s `SpiSlaveLoopback`, which returns each frame's MOSI byte on MISO during the
next frame. So one run checks the MOSI waveform (the target decodes it) and MISO sampling (the
engine's RX FIFO gets the echo). It passed on the first run at 3.125 MHz SCK.

The bench needed G8 as its own 1-bit reg so a bus model can drive it: `tb.v` now has `g8` and
`ui_hi[7:4]`.

## L4: SPI peripheral, clocked by an independent controller (stretch 1)

`sw/firmware/spi_periph_m0.pex` makes an engine an SPI **peripheral** (target): mode 0, MSB
first, 8-bit bytes, any number of bytes per chip-select frame. The external controller drives
SCK (G9), CS_N (G10) and MOSI (G8); the engine drives MISO (G13). Received bytes go to the RX
FIFO; the host queues reply bytes in the TX FIFO ahead of time, and an empty FIFO sends 0x00.

How it works, and the three problems the model tests found while writing it:

- **MISO without losing the byte.** The engine shows the next bit with `mov pins, ::osr`
  (OSR bit-reversed, so OSR[15] lands on the single OUT pin) and only shifts OSR after the
  rising edge (`out null, 1`). So the next reply byte can be loaded and shown before the
  controller has decided whether another byte follows, and kept for the next frame if not.
- **Frame end between bytes.** An engine `wait` sees one pin, but between bytes it must
  notice either SCK rising or CS_N rising. It waits for SCK with a timer timeout (WAIT with
  the timer running retires with FLAG = 1 when the timer expires, isa.md 5.4) and checks CS_N
  on each timeout. The first version checked CS_N once, right after the last falling edge,
  and missed a CS_N that rose a few cycles later: every later reply moved one byte.
- **The timer must stop.** Left running, the timeout fired inside a later bit's `wait` at
  slow SCK. `tmr stop` after the edge fixed it.

Speed limit, measured on the model by sweeping SCK half period, CS_N-to-SCK lead and the gap
between frames (290 combinations each): SCK high and low each need at least 8 cycles
(f_sck <= f_clk / 16, 2.5 MHz at 40 MHz). 7 cycles fails for some phases, 6 always.
`test_spi_periph_too_fast_fails` keeps that check honest.

Tests: `sw/tests/test_e2e.py -k spi_periph` (model: three speeds, random frames with 1-cycle
gaps, late replies, the too-fast case) and `test_spi_peripheral` in `test/test.py` (chip, FF
and SRAM builds: `cocotbext-spi`'s `SpiMaster` at 2 MHz sends 3 frames of 1 to 4 bytes; the
engine's RX FIFO must hold the MOSI bytes and the controller must read the queued replies).
It passed on the chip on the first run. `tb.v` gained 1-bit regs `g9` and `g10` (ORed into
`ui_in`) so a bus model can drive them.

## L4: I2C target, driven by an independent controller (stretch 1)

`sw/firmware/i2c_target.pex` makes an engine an I2C **target** with a 7-bit address (the
host's first TX word): write and read transactions, repeated START, and clock stretching.
SDA = G0 and SCL = G1, open drain. Written bytes arrive in the RX FIFO; bytes the controller
reads come from the TX FIFO (as `byte << 8`). An address that does not match gets no ACK. 61
instructions, so it needs the 64-word IMEM (it does not fit the 32-word fallback build).

How it sees the bus:

- **START**: `wait 0` on SDA, then `jmpf pin` on SCL (EXECCTRL.jmp_pin = SCL): SDA fell
  while SCL was high.
- **STOP and repeated START during a write.** After sampling each bit, the engine snapshots
  the IN window (`snap`) and waits for the pin-change event. If SCL is still high when it
  fires, SDA changed: a STOP if the sampled bit was 0 (SDA rose), a repeated START if it was 1.
  The event covers G0-G7, so G2-G7 must stay still while the target receives.
- **Clock stretching**: SCL is the side-set pin. After each written byte the engine holds SCL
  low (`side 0`) around `push block`, and before each read byte around `pull block`. A slow
  host therefore slows the bus down; no byte is lost.

Speed limit, measured on the model: SCL high and low phases of 7 cycles or more work, 6 fail.
The header asks for 8 (200 ns at 40 MHz). I2C fast mode (400 kHz) has 600 ns high and 1300 ns
low, so it is well inside.

Tests: `sw/tests/test_e2e.py -k i2c_target` (model, with a cycle-level controller model that
respects stretching: write and read at three speeds, another address ignored, write +
repeated START + read, a 6-byte write with the host not reading). A copy of the firmware with
the data-byte ACK removed fails the write test (mutation check). `test_i2c_target` in
`test/test.py` (chip): `cocotbext-i2c`'s `I2cMaster` at 400 kHz runs the same four cases. The
stretched write takes 321 µs against about 158 µs without stretching.

One bench lesson: the host's `fifo_rx` frame sends the RX level first, then pops. A word that
arrives between the two is popped and returned too, so the host must not decide "empty" from
the level byte of the same frame. The tests read `FIFO_STAT` first.

## L4: I2C write against an independent target

`test_i2c_write` runs `sw/firmware/i2c_write` on engine 0 with SDA on G0 and SCL on G1, both
open drain (`PIN_OD`). The target is `cocotbext-i2c`'s `I2cDevice` at address 0x50, which
records the bytes written to it.

I2C needs a real open-drain bus, so `tb.v` models one. Each line is the AND of the pull-up,
the chip (driving low only when `uio_oe` = 1 and `uio_out` = 0), the target model
(`sda_dev`, `scl_dev`) and the bench (`uio_drv`). The chip's `uio_in` reads the bus. So the
chip sees the target's ACK and clock stretching, and the target sees the chip's START,
data and STOP, exactly as on a board with pull-ups.

The test checks both outcomes:

1. Address 0x50 then 0x5A: the target ACKs both and records `[0x5A]`, IRQ flag 0 stays clear,
   the engine returns to `pull block` and both lines are released.
2. Address 0x51: nobody ACKs, the firmware raises IRQ flag 0, sends STOP, discards the data
   byte, and the target records nothing new.

The bench-driven inputs on `uio` are now called `uio_drv` (lockstep randomizes them).

## L4: two protocols at once (pairwise concurrency, plan 14.7)

`test/test_pairs.py` runs two protocols on the two engines at the same time, each against
its own `cocotbext` model, while a third coroutine makes random host reads (ID, TSTAMP must
keep counting, STATUS, engine PCs) on the same SPI bridge:

| Test | Engine 0 | Engine 1 |
|---|---|---|
| `uart_spi` | UART TX on G13 | SPI controller (G14 SCK, G15 MOSI, G8 MISO, G16 CS) |
| `uart_i2c` | I2C write (G0 SDA, G1 SCL, open drain) | UART TX on G13 |
| `spi_i2c` | I2C write | SPI controller |
| `uart_full` | UART TX on G13, 1 Mbaud | UART RX on G8, 250 kbaud, at the same time |
| `spi_ctrl_periph` | SPI peripheral (G8 MOSI, G9 SCK, G10 CS, G13 MISO) | SPI controller at f/20 (G14 SCK, G15 MOSI, G11 MISO, G16 CS) clocking engine 0 |
| `i2c_ctrl_target` | I2C write (G0 SDA, G1 SCL) | I2C target moved to G6 SDA, G7 SCL, on the same open-drain bus |
| `i2c_arbitration` | I2C write (G0 SDA, G1 SCL) | I2C write moved to G6 SDA, G7 SCL, racing for the same bus and target |
| `bridge_uart_spi` | UART RX on G8, 250 kbaud, `chain_out` set | SPI controller (G14 SCK, G15 MOSI, G9 MISO, G16 CS), autopush off |

`spi_ctrl_periph` and `i2c_ctrl_target` are plan 14.7's controller-versus-target tests: both ends of the bus are PEX
firmware, and the bench is only wires (one cycle each way; for I2C each line is the AND of
both pins' drives). The I2C target is re-assembled with its pins moved (`asm()` in the test
replaces its `.config` line), because its pin-change event watches 8 pins from `in_base`:
on G6/G7 that window (G6-G13) leaves out the controller's G0/G1. The SPI test checks both
directions of every byte (the controller gets the peripheral's queued reply, the peripheral
receives the controller's byte); the I2C test also checks that a write to another address is
NACKed.

**Glitch injection** (`test.py::test_i2c_glitch`, plan 14.7): I2C fast mode must ignore
spikes under 50 ns. The bench pulls SDA or SCL low for 2 cycles (50 ns at 40 MHz) about once
every 6 us while `cocotbext-i2c` writes 4 bytes at 400 kHz to the I2C target, then reads 2
back without spikes (the bench controller has no filter of its own). With `PIN_FILT` length
3 on G0/G1 all three seeds are exact after 21-31 spikes each; with the filter off all three
fail (NACKs, lost bytes), so the spikes do reach the engine and the filter is what stops
them.

**Arbitration** (`test_pairs.i2c_arbitration`): `i2c_write` reads SDA back while SCL is high
after every bit; a 1 sent but read as 0 means another controller won. Both engines run
`i2c_write` (engine 1 moved to G6/G7) with both transfers queued while the engines are
disabled, then started on one CTRL write. Same address with data 0x5A against 0x3C: engine 0
loses at the second data bit, raises IRQ 1, releases the bus and drops its last byte, and the
`cocotbext-i2c` target receives engine 1's bytes intact. A second race loses in the address
byte. The model tests (`sw/tests/test_e2e.py`) also start the second controller 1 and 3 cycles
late. Not covered: a controller that starts while another transfer is already running
(`i2c_write` does not watch for a START it did not make), so the host retries after the
other transfer's STOP.

**Bridge with the host idle** (`test_pairs.bridge_uart_spi`): a UART-to-SPI bridge from the
two unchanged programs `uart_rx` and `spi_ctrl_m0`, by configuration only. Engine 0's
`SHIFTCTRL.chain_out` sends each received byte to engine 1's TX FIFO instead of its own RX
FIFO; engine 1's autopush is off, so the MISO bits it shifts in are dropped instead of filling
an RX FIFO nobody reads (which would stall it). The host sets CS_N low once, then makes no SPI
frame at all (a coroutine counts falling edges of the host's `cs_n`: 0) while 32 random bytes
cross; a mode 0 receiver on G14/G15 gets all 32 in order. The bench drives the UART line high
before engine 0 starts: a low idle line read as a start bit garbled the first 7 bytes until the
receiver fell back into frame.

A pass means more than "each protocol works": the engines share the pin block, the
register file and the host bridge, and none of them disturbs the other's bit timing.

Two things the bench needed:

- **One host, several coroutines.** Each stream makes its own host accesses, so
  `SpiHost.frame` takes a lock and frames never interleave. Read-modify-write sequences
  (CTRL, PIN_OWNER) happen in setup, before the streams start.
- **Host bandwidth is real.** Receiving one UART byte costs the host two frames (FIFO_STAT,
  pop), about 13 us with the 3 MHz bench SPI clock. At 1 Mbaud a byte arrives every 10 us
  and the 4-word RX FIFO overflows, so RX runs at 250 kbaud. On a board the host must poll
  at least that fast (or use the IRQ flag); docs/info.md should say so.

The first run failed in the bench itself: it read address 0x04 as TSTAMP (it is IRQ_EN).
The file now uses the generated register names (`pex_regs`), never raw addresses.

```bash
cd test && make                      # 7 tests: the 3 single-protocol ones + 4 pairs
cd test && make SRAM=yes             # the same with the SRAM IMEM
SEED=123 make                        # replay the random host traffic of one run
```

The pair tests are in `COCOTB_TEST_MODULES`, so the `gds` workflow also runs them on the
hardened netlist.

## L4: reset in the middle of a transfer, then reload (plan 14.7)

`test/test_reset.py`. Each round both engines send UART bytes (engine A on G13, engine B open
drain on G2), the host drives G3 as a GPIO, and random host reads share the SPI bridge. At a
random cycle, and at a random point inside the clock period (rst_n is asynchronous), rst_n
goes low for 1-29 cycles, often in the middle of a host SPI frame. Then:

1. From the second clock edge after rst_n falls until the host writes PIN_OWNER, a monitor
   checks every cycle that `uio_oe = 0` and `uo_out[7:2] = 0` (the plan's F-RST-1, by
   simulation). This covers the reset itself, the quiet time after it, and the whole boot
   sequence up to and including enabling and running the engines.
2. ID reads back, CTRL, IRQ_EN and all PIN_OWNER registers read 0.
3. The host reloads everything with the two engines' jobs swapped, so each IMEM gets
   reloaded and the old contents can't help. The streams in the final round must arrive
   intact.

`SEED=` fixes the timings and data; `ROUNDS=` (default 4). With seed 1: 4 resets, 40,569
cycles checked with no pad driven, both final streams intact, 14 s on RTL.

**Mutation check.** With the reset of `PIN_OWNER0` removed from `pex_csr.v`, the test fails
at its first check (25 µs). Gate-level simulation starts every flop at X, so a flop without
a reset fails check 1 or 2 there in the same way. This stands in for the plan's random
initial values (Verilator `--x-initial unique`), which the Icarus bench can't do.

```bash
cd test && SEED=1 make COCOTB_TEST_MODULES=test_reset
```
